# -*- coding: utf-8 -*-
"""L'édition légère de la carte : un extrait honnête des tuiles, en fichiers statiques, pour qui n'a pas les 45 Go.

La carte complète (tuiles.py) range les points de chaque cellule au hasard : les premiers d'une cellule sont un
échantillon de la cellule entière. L'édition légère garde ces premiers points-là, et le nombre total de points de la
cellule : la page donne à chaque point le poids de ceux qu'il représente, comme elle le fait déjà pour la carte complète.

Tout est fait pour un hébergement sans aucun code : la page ne demande que des fichiers entiers (ni plage d'octets, ni
lecture groupée), aucun ne dépasse quelques dizaines de Mo, et rien ne dépend d'un réglage du serveur.

PALIERS. Un palier = un nombre de points gardés par cellule (4, 12, 48, 192) ; chaque palier contient les précédents,
et une édition plus petite est la même avec moins de paliers (mêmes fichiers, rien à recalculer : commande « site »).
La page charge le premier palier d'entrée, puis les autres par paquets, là où l'on s'approche.

Fichiers, dans brut/_cosmos/tuiles_legeres/ (jamais dans brut/_cosmos/tuiles/, qui n'est que lu) :
  carte.json            comme celui des tuiles complètes, plus « extrait » : { points, sur, paliers }
  etiquettes.json, centres.json, centres_sujets.json     copies
  <couche>/cellules.json   comme celui des tuiles, sans la place des textes (cellules: [[numéro, nombre TOTAL], …]), plus
                        « legere » : { niveaux, cotes, points, octets } — un élément par palier
  <couche>/base.bin     le premier palier de chaque cellule, dans l'ordre de cellules.json
  <couche>/p<k>/<paquet>.bin   points ajoutés par le palier k (k >= 1) aux cellules du paquet
  <couche>/t<k>/<paquet>.bin   textes des points de ce palier (k >= 0), même ordre
Paquet : un carré de « cote » x « cote » directions voisines sur une face du cube, toutes distances comprises. Avec
n = 32 / cote : paquet = (face * n + iu // cote) * n + iv // cote. Dans un paquet, les cellules sont dans l'ordre de leur
numéro, et chacune a ses points de rang niveaux[k-1] à niveaux[k] (moins si elle en a moins).
Chaque .bin est comprimé (gzip, reconnu à ses deux premiers octets 1f 8b). Une fois ouvert :
  points   les enregistrements de 48 octets de tuiles.py, rangés par plans : tous les premiers octets, puis tous les
           deuxièmes… (10 % de moins une fois comprimé) ;
  textes   uint32 n, n longueurs en uint32, puis les textes bout à bout (UTF-8, champs séparés par une tabulation).

Ce qui n'est PAS repris, parce que cette édition est faite pour être donnée un jour : dans les sujets rédigés, le porteur
(parfois des noms de personnes), la niche (nos consignes de collecte) et l'idée de lien avec le centre (nos idées) ;
partout, les adresses mail (remplacées par « [adresse retirée] »). Voir CHAMPS_SUJETS.

LES PROBLÉMATIQUES DU WIKI sur la carte : la page lit wiki/index.json (textes, états) et cosmos/lieux.json (où se trouve
chaque sujet cité). Ce second fichier est petit, suivi dans le dépôt, et refait par la commande « lieux » sur une machine qui a
les données complètes, quand le wiki cite de nouveaux sujets. Un sujet (mot-clé ou thème) est placé au milieu de ses
publications (direction moyenne, distance moyenne), comme les noms de régions :
  { format, version, points (taille de la carte mesurée), lieux: { nom: { dir, d, n, serre, code [, comme] } }, introuvables: [nom, …], domaines: { nom: { dir, d, n, cat, code } } }
  n : publications qui portent ce mot ; serre : de 0 (éparpillées dans toutes les directions) à 1 (toutes au même endroit).
  comme : le nom n'est pas un mot de la carte (« electricity price spikes after capacity margin notices ») ; il est mis à la place de la
  plus longue suite de mots qu'il contient et que la carte connaît (« electricity price spikes » ; à longueur égale, la plus publiée),
  et la page le dit. Deux mots au moins : un mot seul trompe (« depressions » d'un terrain mèneraient à la psychiatrie). Rien trouvé : introuvables, pas de trait.
  domaines : les 26 grands domaines de la carte (« Énergie », « Médecine »…), repris de etiquettes.json. La page s'en sert de repères
  quand elle s'ouvre sans les publications.

Usage, depuis la racine du dépôt (numpy seulement, processeur seul, moins de 500 Mo de mémoire, reprend) :
  python cosmos/vitrine.py construire            écrit l'édition légère depuis les tuiles complètes
  python cosmos/vitrine.py tailles               ce que pèse chaque palier
  python cosmos/vitrine.py verifier              compare l'extrait aux tuiles complètes, point par point
  python cosmos/vitrine.py site DOSSIER [--paliers 3]   la page et l'extrait dans un dossier prêt à héberger (ou à donner)
  python cosmos/vitrine.py lieux [--tout]        place les sujets du wiki (les nouveaux seulement, sauf --tout) ; demande
                                                 pyarrow, les liens réels et les codes du moteur ; moins d'une seconde par sujet
  python cosmos/vitrine.py lieux --retard        dit, sans rien calculer, quels sujets du wiki n'ont pas encore été cherchés (code de sortie 1)
  python cosmos/vitrine.py archive FICHIER.zip [--paliers 1]   l'extrait en un seul fichier à donner ; affiche son empreinte SHA-256
  python cosmos/vitrine.py installer FICHIER.zip [SHA-256]     range cet extrait au bon endroit (rien à installer avant, pas même numpy)
Voir la carte : python cosmos/serveur.py --ouvrir. Variables : COSMOS_TUILES (tuiles complètes), COSMOS_LEGERES (sortie).
"""
import gzip
import hashlib
import json
import os
import re
import shutil
import sys
import time
import zipfile

ICI = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(os.path.dirname(ICI), 'brut', '_cosmos')
COMPLETES = os.path.abspath(os.environ.get('COSMOS_TUILES') or os.path.join(CACHE, 'tuiles'))
LEGERES = os.path.abspath(os.environ.get('COSMOS_LEGERES') or os.path.join(CACHE, 'tuiles_legeres'))
WIKI = os.path.join(os.path.dirname(ICI), 'wiki')
LIEUX = os.path.join(ICI, 'lieux.json')
PETITS = set('a an and as at after before between by during for from in into near of on or per the to under vs with without'.split())   # jamais au bord d'un repère
CONNU = 30                                                     # un mot de la carte sert de repère à un nom plus long à partir de ce nombre de publications
LUES = 1000                                                    # publications lues par sujet, au hasard : l'erreur sur le milieu est de l'ordre de 1 %
N_FACE, N_COUCHES = 32, 16                                     # découpage de l'espace (outils.py, espace.js) ; vérifié à la lecture
NIVEAUX = {'oa': [4, 12, 48, 192], 'moissons': [4, 12, 48, 192], 'sujets': [32]}   # points par cellule, palier par palier
COTES = [4, 4, 4, 2]                                           # côté d'un paquet, palier par palier : 384 ou 1 536 paquets
CHAMPS_SUJETS = ['nom', 'sous', 'resume', 'methode', 'date', 'sources', 'id']      # champs gardés pour les sujets rédigés
COMMUNS = ['etiquettes.json', 'centres.json', 'centres_sujets.json']
PAGE = ['index.html', 'style.css', 'espace.js', 'rendu.js', 'couches.js', 'calque.js', 'problematiques.js', 'interface.js']
MAIL = re.compile(rb'[\w.+-]+@[\w-]+(?:\.[\w-]+)+')
VERSION = 1


def note(*a):
    print(time.strftime('[%H:%M:%S]'), *a, flush=True)


def lire_json(*chemin):
    with open(os.path.join(*chemin), encoding='utf-8') as f:
        return json.load(f)


def ecrire(chemin, octets):
    """Écriture d'un seul coup : un fichier à moitié écrit n'existe jamais sous son nom."""
    os.makedirs(os.path.dirname(chemin), exist_ok=True)
    with open(chemin + '.tmp', 'wb') as f:
        f.write(octets)
    os.replace(chemin + '.tmp', chemin)
    return len(octets)


def ecrire_json(chemin, objet, **reglages):
    return ecrire(chemin, json.dumps(objet, ensure_ascii=False, **(reglages or {'separators': (',', ':')})).encode('utf-8'))


def comprimer(octets):
    return gzip.compress(octets, 9, mtime=0)                   # mtime=0 : mêmes données, mêmes octets


def plans(enregistrements):
    """Tableau (n, T) d'octets -> plans d'octets (voir en tête)."""
    return enregistrements.T.tobytes()


def ranger_textes(textes):
    import numpy as np
    return np.array([len(textes)] + [len(t) for t in textes], dtype='<u4').tobytes() + b''.join(textes)


def paquet_de(num, cote):
    """Numéro de paquet d'une cellule (entier ou tableau). Même calcul dans couches.js (Extrait.paquet)."""
    r, n = num // N_COUCHES, N_FACE // cote
    return (r // (N_FACE * N_FACE) * n + r // N_FACE % N_FACE // cote) * n + r % N_FACE // cote


def nettoyer(texte, champs, gardes):
    """Un texte de la couche (octets, champs séparés par une tabulation) : champs gardés seulement, sans adresse mail."""
    if gardes != champs:
        v = texte.split(b'\t')
        texte = b'\t'.join(v[champs.index(c)] if champs.index(c) < len(v) else b'' for c in gardes)
    return MAIL.sub('[adresse retirée]'.encode('utf-8'), texte) if b'@' in texte else texte


class Source:
    """Une couche des tuiles complètes, lue par petits morceaux."""

    def __init__(self, couche):
        import numpy as np
        self.np, self.dossier = np, os.path.join(COMPLETES, couche)
        self.infos = lire_json(self.dossier, 'cellules.json')
        assert (self.infos['n_face'], self.infos['n_couches']) == (N_FACE, N_COUCHES), 'découpage de l\'espace différent de celui de vitrine.py'
        c = np.array(self.infos['cellules'], dtype=np.int64)
        self.num, self.compte, self.debut_texte = c[:, 0], c[:, 1], c[:, 2]
        assert (np.diff(self.num) > 0).all(), 'cellules.json : numéros non croissants'
        self.debut = np.concatenate([[0], np.cumsum(self.compte)[:-1]])
        self.T = self.infos.get('octets', 16)
        self.f = {n: open(os.path.join(self.dossier, n + '.bin'), 'rb') for n in ('points', 'textes_idx', 'textes')}
        attendu = self.infos['n'] * self.T
        assert os.path.getsize(os.path.join(self.dossier, 'points.bin')) == attendu, 'points.bin : %d octets attendus' % attendu

    def points(self, i, a, b):
        """Enregistrements (b - a, T) des points de rang a à b de la cellule i."""
        self.f['points'].seek(int(self.debut[i] + a) * self.T)
        o = self.f['points'].read(int(b - a) * self.T)
        assert len(o) == (b - a) * self.T, 'points.bin : lecture incomplète'
        return self.np.frombuffer(o, self.np.uint8).reshape(-1, self.T)

    def textes(self, i, a, b):
        """Textes (octets) des points de rang a à b de la cellule i."""
        self.f['textes_idx'].seek(int(self.debut[i] + i + a) * 4)
        idx = self.np.frombuffer(self.f['textes_idx'].read(int(b - a + 1) * 4), '<u4').tolist()
        self.f['textes'].seek(int(self.debut_texte[i]) + idx[0])
        o = self.f['textes'].read(idx[-1] - idx[0])
        return [o[x - idx[0]:y - idx[0]] for x, y in zip(idx[:-1], idx[1:])]

    def signature(self, *reglages):
        s = [os.stat(os.path.join(self.dossier, n)) for n in ('points.bin', 'textes.bin', 'textes_idx.bin', 'cellules.json')]
        return json.dumps([VERSION, *reglages, [[x.st_size, int(x.st_mtime)] for x in s]])

    def fermer(self):
        for f in self.f.values():
            f.close()


def construire_couche(couche):
    """Écrit la couche de l'édition légère. Reprend au dernier paquet fait ; refait tout si la source ou les paliers ont changé."""
    import numpy as np
    s = Source(couche)
    niveaux, cotes = NIVEAUX[couche], COTES[:len(NIVEAUX[couche])]
    champs = s.infos['champs']
    gardes = [c for c in CHAMPS_SUJETS if c in champs] if couche == 'sujets' else champs
    sortie = os.path.join(LEGERES, couche)
    f_etat = os.path.join(sortie, '_etat.json')
    signature = s.signature(niveaux, cotes, gardes)
    etat = lire_json(f_etat) if os.path.exists(f_etat) else {}
    if etat.get('signature') != signature:
        etat = {'signature': signature, 'octets': {}}          # par grand paquet : octets écrits, palier par palier
    t0 = time.time()

    base = np.concatenate([s.points(i, 0, min(s.compte[i], niveaux[0])) for i in range(len(s.num))])
    o_base = ecrire(os.path.join(sortie, 'base.bin'), comprimer(plans(base)))
    par_grand = paquet_de(s.num, max(cotes))                   # on lit par grands paquets : chaque cellule n'est lue qu'une fois
    grands = np.unique(par_grand)
    for q in grands:
        if str(q) in etat['octets']:
            continue
        pts, tex = [{} for _ in niveaux], [{} for _ in niveaux]
        for i in np.flatnonzero(par_grand == q):
            fin, a = int(min(s.compte[i], niveaux[-1])), 0
            p, t = s.points(i, 0, fin), [nettoyer(x, champs, gardes) for x in s.textes(i, 0, fin)]
            for k, n in enumerate(niveaux):
                b = min(fin, n)
                if b > a:
                    w = int(paquet_de(s.num[i], cotes[k]))
                    pts[k].setdefault(w, []).append(p[a:b])
                    tex[k].setdefault(w, []).extend(t[a:b])
                    a = b
        octets = [0] * len(niveaux)
        for k in range(len(niveaux)):
            for w in tex[k]:
                octets[k] += ecrire(os.path.join(sortie, 't%d' % k, '%04d.bin' % w), comprimer(ranger_textes(tex[k][w])))
                if k:
                    octets[k] += ecrire(os.path.join(sortie, 'p%d' % k, '%04d.bin' % w), comprimer(plans(np.concatenate(pts[k][w]))))
        etat['octets'][str(q)] = octets
        if len(etat['octets']) % 32 == 0:
            ecrire_json(f_etat, etat)
            note('  %s : %d paquets sur %d (%.0f s)' % (couche, len(etat['octets']), len(grands), time.time() - t0))
    ecrire_json(f_etat, etat)

    octets = np.array(list(etat['octets'].values()), dtype=np.int64).sum(0)
    octets[0] += o_base
    infos = {k: v for k, v in s.infos.items() if k not in ('cellules', 'base', 'champs')}
    infos.update({'champs': gardes, 'base': niveaux[0], 'cellules': np.stack([s.num, s.compte], 1).tolist(),
                  'legere': {'niveaux': niveaux, 'cotes': cotes, 'octets': octets.tolist(),
                             'points': [int(np.minimum(s.compte, n).sum()) for n in niveaux]}})
    ecrire_json(os.path.join(sortie, 'cellules.json'), infos)
    s.fermer()
    note('couche %s : %s points par palier, %s Mo (%.0f s)' % (couche, infos['legere']['points'], [round(o / 1e6, 1) for o in infos['legere']['octets']], time.time() - t0))


def ecrire_carte(origine, dossier):
    """carte.json de l'édition : celui des tuiles complètes, plus « extrait » (compté dans les couches du dossier)."""
    carte, points, sur, paliers = lire_json(origine, 'carte.json'), 0, 0, 1
    for c in carte['couches']:
        l = lire_json(dossier, c['cle'], 'cellules.json')['legere']
        points, sur, paliers = points + l['points'][-1], sur + c['n'], max(paliers, len(l['niveaux']))
    carte['extrait'] = {'points': points, 'sur': sur, 'paliers': paliers}
    ecrire_json(os.path.join(dossier, 'carte.json'), carte, indent=1)
    return carte['extrait']


def construire():
    assert os.path.normcase(os.path.realpath(LEGERES)) != os.path.normcase(os.path.realpath(COMPLETES)), 'l\'édition légère ne s\'écrit pas dans les tuiles complètes'
    if not os.path.exists(os.path.join(COMPLETES, 'carte.json')):
        sys.exit('tuiles complètes absentes (%s) : seule une machine qui les a peut construire l\'extrait' % COMPLETES)
    for c in lire_json(COMPLETES, 'carte.json')['couches']:
        construire_couche(c['cle'])
    for f in COMMUNS:
        if os.path.exists(os.path.join(COMPLETES, f)):
            shutil.copyfile(os.path.join(COMPLETES, f), os.path.join(LEGERES, f))
    e = ecrire_carte(COMPLETES, LEGERES)
    note('extrait : %d points sur %d, dans %s' % (e['points'], e['sur'], LEGERES))
    tailles()


def fichiers(dossier, couche, paliers):
    """Les fichiers .bin d'une couche pour ses « paliers » premiers paliers : calculés d'après les comptes, pas devinés
    dans le dossier (un reste d'une construction d'avant n'est jamais pris). Rend (cellules.json, liste de chemins)."""
    infos = lire_json(dossier, couche, 'cellules.json')
    l, sortie = infos['legere'], ['base.bin']
    for k in range(min(paliers, len(l['niveaux']))):
        bas = l['niveaux'][k - 1] if k else 0
        for w in sorted({paquet_de(num, l['cotes'][k]) for num, n in infos['cellules'] if n > bas}):
            sortie += ['t%d/%04d.bin' % (k, w)] + (['p%d/%04d.bin' % (k, w)] if k else [])
    return infos, sortie


def exiger(dossier=None, quoi='Les publications ne sont pas'):
    """Arrête la commande avec une phrase claire, avant d'avoir rien écrit, si les données dont elle a besoin ne sont pas là."""
    dossier = dossier or LEGERES
    if not os.path.isfile(os.path.join(dossier, 'carte.json')):
        sys.exit('%s sur cette machine (dossier attendu : %s).\n'
                 'Cette commande en a besoin. Ce qui marche sans, et pourquoi : cosmos/VITRINE.md' % (quoi, dossier))


def tailles():
    """Pour chaque palier (et tous ceux d'avant) : points, octets, nombre de fichiers, plus gros fichier. Mesuré sur le disque."""
    exiger()
    carte = lire_json(LEGERES, 'carte.json')
    communs = [os.path.getsize(os.path.join(LEGERES, f)) for f in COMMUNS + ['carte.json'] if os.path.exists(os.path.join(LEGERES, f))]
    print('%-7s %12s %7s %9s %9s %9s' % ('paliers', 'points', 'part', 'Mo', 'fichiers', 'plus gros'))
    for p in range(1, carte['extrait']['paliers'] + 1):
        points, tous = 0, list(communs)
        for c in carte['couches']:
            infos, liste = fichiers(LEGERES, c['cle'], p)
            tous += [os.path.getsize(os.path.join(LEGERES, c['cle'], f)) for f in liste + ['cellules.json']]
            points += infos['legere']['points'][:p][-1]
        print('%-7d %12d %6.2f%% %9.1f %9d %9.1f' % (p, points, 100 * points / carte['extrait']['sur'], sum(tous) / 1e6, len(tous), max(tous) / 1e6))


def verifier(echantillon=400):
    """Relit l'édition légère et la compare aux tuiles complètes : tous les points du premier palier, puis des fichiers
    pris au hasard dans tous les paliers (points octet par octet, textes champ par champ). S'arrête au premier écart."""
    exiger()
    exiger(COMPLETES, 'La carte complète n\'est pas')
    import numpy as np
    alea = np.random.default_rng(0)
    for c in lire_json(LEGERES, 'carte.json')['couches']:
        s, (infos, liste) = Source(c['cle']), fichiers(LEGERES, c['cle'], 99)
        absents = [f for f in liste if not os.path.exists(os.path.join(LEGERES, c['cle'], f))]
        assert not absents, 'fichiers absents : %s' % absents[:3]
        l, champs, gardes = infos['legere'], s.infos['champs'], infos['champs']
        assert infos['cellules'] == np.stack([s.num, s.compte], 1).tolist(), 'cellules.json : comptes différents'

        def ouvrir(f):
            with open(os.path.join(LEGERES, c['cle'], f), 'rb') as g:
                return gzip.decompress(g.read())
        base = np.frombuffer(ouvrir('base.bin'), np.uint8).reshape(s.T, -1).T
        assert (base == np.concatenate([s.points(i, 0, min(s.compte[i], l['niveaux'][0])) for i in range(len(s.num))])).all(), 'base.bin : points différents'
        vus, choisis = [len(base), 0], alea.permutation([f for f in liste if f != 'base.bin'])[:echantillon]
        for f in choisis:
            k, w = int(f[1]), int(f[3:7])
            bas, haut = l['niveaux'][k - 1] if k else 0, l['niveaux'][k]
            cel = [i for i in np.flatnonzero(paquet_de(s.num, l['cotes'][k]) == w) if s.compte[i] > bas]
            o = ouvrir(f)
            if f[0] == 'p':
                p = np.frombuffer(o, np.uint8).reshape(s.T, -1).T
                attendu = np.concatenate([s.points(i, bas, min(s.compte[i], haut)) for i in cel])
                assert p.shape == attendu.shape and (p == attendu).all(), f + ' : points différents'
                vus[0] += len(p)
            else:
                n = int(np.frombuffer(o, '<u4', 1)[0])
                bouts = (np.concatenate([[0], np.cumsum(np.frombuffer(o, '<u4', n, 4).astype(np.int64))]) + 4 + 4 * n).tolist()
                lus = [o[a:b] for a, b in zip(bouts[:-1], bouts[1:])]
                attendu = [nettoyer(t, champs, gardes) for i in cel for t in s.textes(i, bas, min(s.compte[i], haut))]
                assert bouts[-1] == len(o) and lus == attendu, f + ' : textes différents'
                assert not any(MAIL.search(t) for t in lus), f + ' : adresse mail'
                vus[1] += n
        s.fermer()
        note('couche %s : identique aux tuiles complètes (%d points et %d textes comparés, %d fichiers sur %d)' % (c['cle'], *vus, len(choisis) + 1, len(liste)))


def archive(fichier, paliers):
    """L'extrait (ses « paliers » premiers paliers, un par défaut) dans un seul fichier .zip, à donner. Mêmes données, mêmes
    octets, même empreinte. Rien n'est comprimé une seconde fois : les .bin le sont déjà."""
    exiger()
    def lire(*c):
        with open(os.path.join(LEGERES, *c), 'rb') as f:
            return f.read()
    paliers, points = paliers or 1, 0
    contenu = {f: lire(f) for f in COMMUNS if os.path.exists(os.path.join(LEGERES, f))}
    carte = lire_json(LEGERES, 'carte.json')
    for c in carte['couches']:
        infos, liste = fichiers(LEGERES, c['cle'], paliers)
        infos['legere'] = {k: v[:paliers] for k, v in infos['legere'].items()}
        points += infos['legere']['points'][-1]
        contenu.update({c['cle'] + '/' + f: lire(c['cle'], f) for f in liste})
        contenu[c['cle'] + '/cellules.json'] = json.dumps(infos, ensure_ascii=False, separators=(',', ':')).encode('utf-8')
    carte['extrait'].update({'points': points, 'paliers': min(paliers, carte['extrait']['paliers'])})
    contenu['carte.json'] = json.dumps(carte, ensure_ascii=False, indent=1).encode('utf-8')
    fichier = os.path.abspath(fichier)
    with zipfile.ZipFile(fichier + '.tmp', 'w', zipfile.ZIP_STORED) as z:
        for nom in sorted(contenu):
            fiche = zipfile.ZipInfo('tuiles_legeres/' + nom, (2026, 1, 1, 0, 0, 0))
            fiche.create_system = 3                            # même archive, que la machine soit sous Windows ou non
            z.writestr(fiche, contenu[nom])
    os.replace(fichier + '.tmp', fichier)
    note('archive : %d points sur %d, %.1f Mo, %d fichiers, dans %s' % (points, carte['extrait']['sur'], os.path.getsize(fichier) / 1e6, len(contenu), fichier))
    print('SHA-256 : ' + empreinte(fichier))


def empreinte(fichier):
    h = hashlib.sha256()
    with open(fichier, 'rb') as f:
        for bloc in iter(lambda: f.read(1 << 20), b''):
            h.update(bloc)
    return h.hexdigest()


FICHIER_MAX, ARCHIVE_MAX = 256 << 20, 1 << 30                 # une fois dépliés ; l'archive du 22/12/2026 pèse 43 Mo


def installer(fichier, attendue=None):
    """Déplie une archive à la place de l'édition légère. L'archive vient d'ailleurs : son empreinte est comparée si on la
    donne, seuls des noms de la forme attendue sont écrits (aucun chemin qui sortirait du dossier, aucun nom réservé par
    Windows), et une archive qui se déplierait en plus de 1 Go est refusée avant d'être lue."""
    if not os.path.isfile(fichier):
        sys.exit('archive introuvable : ' + fichier)
    if attendue and empreinte(fichier) != attendue.lower():
        sys.exit('empreinte différente de celle attendue : le fichier est abîmé, ou ce n\'est pas le bon. Rien n\'a été écrit.')
    if not zipfile.is_zipfile(fichier):
        sys.exit('ce fichier n\'est pas une archive .zip : ' + fichier)
    with zipfile.ZipFile(fichier) as z:
        noms = z.namelist()
        bon = re.compile(r'tuiles_legeres/(?!(?i:con|nul|aux|prn|(?:com|lpt)[0-9])\b)(?:\w+\.json|\w+/(?:cellules\.json|base\.bin|[pt]\d/\d{4}\.bin))', re.ASCII)
        mauvais = [n for n in noms if not bon.fullmatch(n)]
        if mauvais or 'tuiles_legeres/carte.json' not in noms:
            sys.exit('cette archive n\'est pas une édition légère de la carte (%s). Rien n\'a été écrit.' % (mauvais[0][:80] if mauvais else 'carte.json absent'))
        tailles = [i.file_size for i in z.infolist()]          # zipfile ne rend jamais plus que la taille annoncée
        if len({n.lower() for n in noms}) != len(noms):        # sous Windows, « Oa » et « oa » sont le même dossier
            sys.exit('cette archive contient deux fois le même nom. Rien n\'a été écrit.')
        if max(tailles) > FICHIER_MAX or sum(tailles) > ARCHIVE_MAX:
            sys.exit('cette archive se déplierait en %d Mo : ce n\'est pas une édition légère de la carte. Rien n\'a été écrit.' % (sum(tailles) >> 20))
        if not attendue:
            note('empreinte non donnée : rien ne dit d\'où vient cette archive. La sienne est ' + empreinte(fichier))
        if z.testzip():
            sys.exit('archive abîmée (%s). Rien n\'a été écrit.' % z.testzip())
        for n in sorted(noms, key=lambda n: n == 'tuiles_legeres/carte.json'):   # en dernier : sans carte.json, le serveur sait que ce n'est pas fini
            ecrire(os.path.join(LEGERES, *n.split('/')[1:]), z.read(n))
    note('%d fichiers rangés dans %s' % (len(noms), LEGERES))
    print('Pour voir la carte : python cosmos/serveur.py --ouvrir')


def sujets_du_wiki():
    """Noms des sujets cités par les problématiques (les deux bouts et les intermédiaires). Le nom fait foi, pas le numéro."""
    noms = set()
    for p in lire_json(WIKI, 'index.json')['problematiques']:
        noms |= {x['nom'] for x in [p.get('cible_A'), p.get('source_B'), *(p.get('intermediaires') or [])] if x and x.get('nom')}
    return sorted(noms)


def retard():
    """Sujets cités par le wiki que lieux.json ne connaît pas (ni placés, ni notés introuvables) : la page ne peut pas les relier."""
    vus = lire_json(LIEUX) if os.path.exists(LIEUX) else {'lieux': {}}
    return [n for n in sujets_du_wiki() if n not in vus['lieux'] and n not in vus.get('introuvables', [])]


def morceaux(nom):
    """Suites d'au moins deux mots contenues dans un nom, par longueur, de la plus longue à la plus courte ; chacune aussi au singulier ou au pluriel."""
    mots, rendu = re.findall(r"[\w'’-]+", nom.lower()), []
    for taille in range(len(mots), 1, -1):
        suites = [' '.join(m) for m in (mots[i:i + taille] for i in range(len(mots) - taille + 1)) if not {m[0], m[-1]} & PETITS]
        rendu.append([f for s in suites for f in ([s, s[:-3] + 'y', s[:-1]] if s.endswith('ies') else [s, s[:-1]] if s.endswith('s') and not s.endswith('ss') else [s, s + 's'])])
    return rendu


def lieux(tout=False):
    """Écrit lieux.json : la place de chaque sujet du wiki. Chemin : mot -> ses publications (index inversé des liens réels) ->
    leur rang parmi les publications gardées -> leur ligne dans le moteur -> direction, distance, code. Lectures seulement."""
    if not os.path.exists(os.path.join(CACHE, 'liens_reels', 'noeuds.parquet')):
        sys.exit('Placer les sujets demande la carte complète et ses liens (dossier attendu : %s). Rien n\'a été écrit.' % os.path.join(CACHE, 'liens_reels'))
    import numpy as np
    import pyarrow as pa
    import pyarrow.compute as pc
    import pyarrow.parquet as pq
    liens, moteur = os.path.join(CACHE, 'liens_reels'), os.path.join(CACHE, 'moteur', 'oa')
    lire = lambda *c: np.load(os.path.join(*c), mmap_mode='r')
    direction, dist, code, ligne = (lire(moteur, f + '.npy') for f in ('dir', 'd', 'code', 'gardes_rang'))
    rang, post, debut = lire(liens, 'places_gidx.npy'), lire(liens, 'post.npy'), lire(liens, 'post_ptr.npy')
    assert len(rang) == len(ligne) == len(dist), 'liens réels et moteur ne portent pas sur les mêmes publications'
    noms = sujets_du_wiki()
    ancien = lire_json(LIEUX) if os.path.exists(LIEUX) and not tout else {}
    faits = ancien['lieux'] if ancien.get('version') == VERSION and ancien.get('points') == len(dist) else {}
    faits = {n: v for n, v in faits.items() if n in set(noms)}
    voulus = [n for n in noms if n not in faits]
    suites = {n: morceaux(n) for n in voulus}
    t = pq.read_table(os.path.join(liens, 'noeuds.parquet'), columns=['nom'])['nom']
    ou = np.flatnonzero(pc.is_in(t, value_set=pa.array(sorted({*voulus, *(f for l in suites.values() for fs in l for f in fs)}), pa.string())).to_numpy(zero_copy_only=False))
    noeud = {}
    for i in ou:                                               # un thème et un mot-clé peuvent avoir le même nom : le plus fourni
        n = t[int(i)].as_py()
        if n not in noeud or debut[i + 1] - debut[i] > debut[noeud[n] + 1] - debut[noeud[n]]:
            noeud[n] = int(i)

    combien = lambda n: int(debut[noeud[n] + 1] - debut[noeud[n]]) if n in noeud else 0
    def placer(n):
        if not combien(n):
            return None
        a, b = int(debut[noeud[n]]), int(debut[noeud[n] + 1])
        choix = a + np.sort(np.random.default_rng(b - a).choice(b - a, min(b - a, LUES), replace=False))   # même mot, même tirage
        l = np.sort(np.asarray(ligne[np.sort(np.asarray(rang[np.asarray(post[choix])]))]).astype(np.int64))
        l = l[l > 0] - 1                                       # 0 : publication absente du moteur
        if not len(l):
            return None
        m = (np.asarray(direction[l]).astype(np.float64) / 32767).mean(0)
        return {'dir': [round(float(x), 4) for x in m / (np.linalg.norm(m) + 1e-9)], 'd': round(float(np.asarray(dist[l]).mean() / 65535), 4),
                'n': b - a, 'serre': round(float(np.linalg.norm(m)), 2), 'code': [round(float(x), 1) for x in np.asarray(code[l][:, :32]).mean(0)]}

    for n in voulus:
        v = placer(n)
        for formes in suites[n]:                               # nom libre : la plus longue suite connue ; à longueur égale, la plus publiée
            repere = max(formes, key=combien, default='')
            if not v and combien(repere) >= CONNU:
                v = placer(repere)
                v = v and {**v, 'comme': repere}
        if v:
            faits[n] = v
    absents = [n for n in noms if n not in faits]
    f = next((f for f in (os.path.join(d, 'etiquettes.json') for d in (COMPLETES, LEGERES)) if os.path.exists(f)), None)
    domaines = {r['nom']: {'dir': r['dir'], 'd': r['d'], 'n': r['n'], 'cat': r['cat'], 'code': r.get('code')} for r in (lire_json(f) if f else []) if r['niveau'] == 0} or (lire_json(LIEUX).get('domaines', {}) if os.path.exists(LIEUX) else {})
    corps, grands = (',\n'.join('  %s: %s' % (json.dumps(n, ensure_ascii=False), json.dumps(d[n], separators=(',', ':'))) for n in sorted(d)) for d in (faits, domaines))   # une ligne par sujet
    ecrire(LIEUX, ('{"format": "cosmos-lieux", "version": %d, "points": %d,\n "lecture": "Fait par cosmos/vitrine.py lieux : où se trouvent, sur la carte, '
                   'les sujets cités par le wiki, et les grands domaines.",\n "lieux": {\n%s\n },\n "introuvables": %s,\n "domaines": {\n%s\n }}\n' % (VERSION, len(dist), corps, json.dumps(absents, ensure_ascii=False), grands)).encode('utf-8'))
    note('%d sujets placés (%d nouveaux, %d par un mot contenu dans leur nom), %d introuvables%s, dans %s' % (len(faits), len(set(voulus) & set(faits)), sum('comme' in v for v in faits.values()), len(absents), ' : ' + ', '.join(absents[:10]) if absents else '', LIEUX))


def site(dossier, paliers):
    """Un dossier prêt à être hébergé tel quel : la page, les problématiques, et l'extrait réduit à ses « paliers » premiers paliers.
    N'envoie rien nulle part. Un dossier qui n'est pas vide et n'est pas déjà un site fait ici est refusé."""
    dossier = os.path.abspath(dossier)
    if os.path.isdir(dossier) and os.listdir(dossier) and not os.path.exists(os.path.join(dossier, 'tuiles', 'carte.json')):
        sys.exit('ce dossier n\'est pas vide, et ce n\'est pas un site déjà fait ici : ' + dossier)
    exiger()
    paliers, tuiles = paliers or 99, os.path.join(dossier, 'tuiles')
    os.makedirs(tuiles, exist_ok=True)
    copies = [(os.path.join(ICI, f), os.path.join(dossier, f)) for f in PAGE]
    copies += [(os.path.join(LEGERES, f), os.path.join(tuiles, f)) for f in COMMUNS if os.path.exists(os.path.join(LEGERES, f))]
    copies += [(LIEUX, os.path.join(dossier, 'lieux.json'))] if os.path.exists(LIEUX) else []
    for sous in ('problematiques', 'suivi'):                   # les pages du wiki que la page sait afficher
        copies += [(os.path.join(r, f), os.path.join(dossier, 'wiki', os.path.relpath(os.path.join(r, f), WIKI))) for r, _, fs in os.walk(os.path.join(WIKI, sous)) for f in fs if f.endswith('.md')]
    if os.path.exists(os.path.join(WIKI, 'index.json')):
        copies.append((os.path.join(WIKI, 'index.json'), os.path.join(dossier, 'wiki', 'index.json')))
    ecrire(os.path.join(dossier, '.nojekyll'), b'')            # GitHub Pages : donner les fichiers tels quels (sinon les pages .md sont transformées)
    for c in lire_json(LEGERES, 'carte.json')['couches']:
        infos, liste = fichiers(LEGERES, c['cle'], paliers)
        copies += [(os.path.join(LEGERES, c['cle'], f), os.path.join(tuiles, c['cle'], f)) for f in liste]
        infos['legere'] = {k: v[:paliers] for k, v in infos['legere'].items()}
        ecrire_json(os.path.join(tuiles, c['cle'], 'cellules.json'), infos)
    for de, vers in copies:
        os.makedirs(os.path.dirname(vers), exist_ok=True)
        shutil.copyfile(de, vers)
    e = ecrire_carte(LEGERES, tuiles)
    faits = [v for _, v in copies] + [os.path.join(tuiles, 'carte.json')] + [os.path.join(tuiles, c['cle'], 'cellules.json') for c in lire_json(tuiles, 'carte.json')['couches']]
    poids = [os.path.getsize(f) for f in faits]
    note('site : %d points sur %d, %.1f Mo, %d fichiers, le plus gros %.1f Mo, dans %s' % (e['points'], e['sur'], sum(poids) / 1e6, len(poids), max(poids) / 1e6, dossier))


if __name__ == '__main__':
    args, paliers = sys.argv[1:], 0
    if {'-h', '--help'} & set(args):
        print(__doc__[__doc__.index('Usage'):].strip())
        sys.exit()
    if '--paliers' in args:
        i = args.index('--paliers')
        if not args[i + 1:] or not args[i + 1].isdigit() or args[i + 1] == '0':
            sys.exit('--paliers attend un nombre : 1, 2, 3 ou 4')
        paliers = int(args[i + 1])
        del args[i:i + 2]
    if args == ['construire']:
        construire()
    elif args == ['tailles']:
        tailles()
    elif args == ['verifier']:
        verifier()
    elif args in (['lieux'], ['lieux', '--tout']):
        lieux('--tout' in args)
    elif args == ['lieux', '--retard']:
        r = retard()
        note('lieux.json : %s' % ('%d sujets en retard' % len(r) if r else 'à jour, tous les sujets du wiki ont été cherchés'))
        sys.exit('lieux.json est en retard : %d sujets du wiki jamais cherchés (python cosmos/vitrine.py lieux) : %s' % (len(r), ', '.join(r[:10])) if r else 0)
    elif len(args) == 2 and args[0] == 'archive':
        archive(args[1], paliers)
    elif len(args) in (2, 3) and args[0] == 'installer':
        installer(*args[1:])
    elif len(args) == 2 and args[0] == 'site':
        site(args[1], paliers)
    else:
        sys.exit('usage : python cosmos/vitrine.py construire | tailles | verifier | lieux [--tout | --retard] | site DOSSIER [--paliers 1 à 4]\n        archive FICHIER.zip [--paliers 1 à 4] | installer FICHIER.zip [SHA-256]')

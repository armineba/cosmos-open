# -*- coding: utf-8 -*-
"""Les liens du cosmos, précalculés : index par groupes de sens, graphe des voisins de chaque publication, micro-thèmes.
Module de moteur.py (commande « moteur.py liens » pour construire ; les requêtes passent par moteur.py).

POURQUOI
  Balayer les 312 millions de codes à chaque requête coûte des secondes, et ne dit rien des liens entre points.
  Ici tout est calculé une fois : chaque requête ne lit plus que quelques groupes, et les voisins de chaque point,
  les liens entre micro-thèmes, sont déjà écrits.

MÉTHODE
  1. Groupes (« kmeans ») : k-moyennes sphériques sur la carte graphique, sur un échantillon (32 points par groupe,
     pris par blocs de 4 096 lignes), environ TAILLE points par groupe. Puis les groupes sont eux-mêmes regroupés
     (√C « super-groupes ») et numérotés super-groupe par super-groupe, les plus proches du centre d'abord :
     deux groupes de numéros voisins sont voisins de sens (lecture et auto-jointure locales).
  2. Rangement (« ranger ») : chaque publication est affectée à son groupe (le centre le plus ressemblant, cherché
     en deux étages sur la carte graphique : 92,8 % des points dans le groupe exact, « accord_exact »), écrite dans un seau (fichier temporaire par tranche de groupes), puis chaque seau
     est trié et écrit dans des copies rangées des colonnes : groupe par groupe, et dans un groupe les publications
     « qualité » (citations ≥ CITES_PISTE) d'abord, puis par d croissant. Une requête filtrée sur la qualité ne lit
     que le début de chaque groupe ; la zone du centre (d petit) est un début de chaque segment.
     Les statistiques de chaque groupe (micro-thème) sont calculées au passage.
  3. Graphe (« graphe ») : pour chaque point, ses K plus proches parmi les points des SONDES groupes les plus proches
     du sien (lui compris), par produit matriciel en demi-précision sur la carte graphique, super-groupe par
     super-groupe (les codes du voisinage sont montés une fois). Au passage, le nombre de liens point à point
     qui vont de chaque groupe vers chacun de ses groupes voisins.
  4. Mesures (« mesures ») : rappel du graphe et de l'index par rapport au balayage complet, tailles, temps.
  Garde-fous (relecture du 21/12/2026) : une étape refuse de partir si celle dont elle dépend n'est pas finie dans
  CET état, donc pour ces codes (ranger ← kmeans ; graphe, graphe2, richesse ← ranger ; mesures, mesures2, manifeste
  ← graphe). etat.json : chaque étape relit l'état du disque et n'y remplace que sa partie (verrou court, écriture
  atomique) : deux étapes lancées ensemble ne s'effacent plus l'avancement. Richesse, étalon d et couches gardent
  l'empreinte de ce pour quoi ils ont été faits (rangement, signature des codes, codes de la couche) et sont refaits
  (ou pas servis) quand elle change. Le manifeste porte aussi une empreinte des petits fichiers entiers et des
  fichiers rangés par ligne (rang, richesse_lignes).

FORMAT COMPACT DU GRAPHE (sans perte : les K voisins exacts trouvés, rien d'approché en plus)
  Les points sont numérotés dans l'ordre rangé (« position » p ; ordre.npy : p -> ligne d'origine, rang.npy :
  ligne -> p). Un voisin d'un point du groupe c est écrit comme sa place v dans la suite des points des SONDES
  groupes candidats de c (groupe_voisins.npy), mis bout à bout : v < quelques dizaines de milliers.
  Les K valeurs v d'un point sont triées, puis écrites en écarts (la première telle quelle) sur une même largeur
  de w bits (w propre au point, graphe_largeur.npy) : 2w octets par point, dans graphe.bin, à la suite.
  graphe_blocs.npy donne l'octet de début de chaque bloc de 64 points. La force d'un lien n'est pas stockée :
  elle est recalculée à la lecture depuis les deux codes (exacte, pas arrondie).

FICHIERS (brut/_cosmos/moteur/liens/)
  etat.json            paramètres, avancement de chaque étape (reprise), signature des codes lus
  groupe_centre.npy    float32 (C, D) centres normalisés (espace de reduction.npz, avant « echelle »)
  groupe_debut.npy     int64 (C+1) première position de chaque groupe ; groupe_nq.npy uint32 (C) points qualité
  super_debut.npy      int64 (S+1) premier groupe de chaque super-groupe
  groupe_voisins.npy   int32 (C, SONDES) groupes les plus proches (lui-même d'abord) ; groupe_sims.npy float16
  groupe_liens.npy     uint32 (C, SONDES) liens du graphe qui vont du groupe vers chacun de ces groupes
  groupe_cat.npy, groupe_cat_q.npy  uint32 (C, 8) effectifs par constellation (tous, qualité)
  groupe_an.npy        uint8 (C, 3) quartiles des années connues (octet an) ; groupe_d.npy uint16 d moyen x 65535
  groupe_theme.npy     uint16 (C) thème dominant ; groupe_theme_part.npy uint8 part x 255
  groupe_reps.npy      uint32 (C, 5) lignes des représentants : les plus citées parmi la moitié la plus proche du centre
  tri_code.npy, tri_d.npy, tri_cat.npy, tri_an.npy, tri_cites.npy   colonnes rangées ; ordre.npy, rang.npy
  graphe.bin, graphe_largeur.npy, graphe_blocs.npy   le graphe compact
  sujets_voisins.npy … (couches sujets, moissons) : uint32 (n, K) lignes oa des K plus proches, *_groupe.npy ;
                       sujets_couche.json : signatures des codes pour lesquels ils ont été faits
  super_centre.npy, fiches*, etalon_d.npz (porte la signature des codes), richesse_*, tri_richesse.npy,
  titres_*.npy (titre exact -> publications), graphe2*, groupe_voisins2.npy (graphe version 2) : voir les étapes du même nom.
"""
import bisect
import contextlib
import html
import json
import math
import os
import re
import sys
import time
import unicodedata

import numpy as np

import moteur as M
import titres_rust
from outils import CACHE, note

DOSSIER = os.path.join(M.MOTEUR, 'liens')
F_ETAT = os.path.join(DOSSIER, 'etat.json')
F_JOURNAL = os.path.join(M.MOTEUR, 'liens.log')
TEMP = os.path.join(CACHE, '_liens_' + os.path.basename(M.MOTEUR))      # fichiers temporaires (retirés à la fin)
K = 16                     # voisins par point
TAILLE = 1200              # points par groupe visés
SONDES = 32                # groupes candidats de l'auto-jointure (et voisins retenus par groupe)
PAR_GROUPE_KM = 32         # points d'entraînement des k-moyennes par groupe
POINTS_SEAU = 1 << 21      # points par seau (fichier temporaire du rangement)
MORCEAU = 1 << 21          # lignes lues à la fois au rangement
BLOC_GRAPHE = 64           # points par bloc de l'index des débuts du graphe
TRI = ['code', 'd', 'cat', 'an', 'cites']
NB_REPS = 5


def dire(*x):
    note(*x)
    with open(F_JOURNAL, 'a', encoding='utf-8') as f:
        print(time.strftime('[%Y-%m-%d %H:%M:%S]'), *x, file=f)


def fichier(nom, ext='.npy'):
    return os.path.join(DOSSIER, nom + ext)


def lire_etat():
    return json.load(open(F_ETAT, encoding='utf-8')) if os.path.exists(F_ETAT) else None


_EN_COURS = {'parties': None}


def seul(nom):
    """Une étape qui écrit de gros fichiers ne tourne qu'une fois à la fois : fichier verrouillé par le système, rendu même
    si le programme est coupé (relecture du 21/12/2026 : lancée deux fois, graphe2 tronquait graphe2.bin sous le premier)."""
    os.makedirs(DOSSIER, exist_ok=True)
    f = open(os.path.join(DOSSIER, '_%s.verrou' % nom), 'a+')
    try:
        f.seek(0)
        if os.name == 'nt':
            import msvcrt
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        f.close()
        sys.exit('liens : étape %s refusée — un autre programme la fait déjà' % nom)
    return f


def exclusif(nom):
    """Décorateur des étapes qui ont leur propre fichier d'état (fiches, richesse, titres) : une seule à la fois."""
    import functools

    def deco(f):
        @functools.wraps(f)
        def g(*a, **k):
            with contextlib.closing(seul(nom)):
                return f(*a, **k)
        return g
    return deco


def partie(*parties):
    """Décorateur d'étape : pendant l'étape, ecrire_etat(etat) ne remplace dans etat.json que ces parties (nom d'étape,
    chemin, ou fonction de l'état qui rend des chemins)."""
    import functools

    def deco(f):
        @functools.wraps(f)
        def g(*a, **k):
            avant = _EN_COURS['parties']
            _EN_COURS['parties'] = parties
            tenu = seul(parties[0]) if isinstance(parties[0], str) else None
            try:
                return f(*a, **k)
            finally:
                _EN_COURS['parties'] = avant
                if tenu:
                    tenu.close()
        return g
    return deco


def ecrire_etat(e, *parties):
    """Sans « parties » : écrit l'état entier (nouvelle construction). Avec : lecture, fusion, écriture atomique — seules
    ces parties (nom d'étape, ou chemin comme ('mesures', 'latence')) sont remplacées dans l'état du disque (mêmes codes),
    et l'avancement des autres étapes lu sur le disque revient dans e. Deux constructions qui tournent ensemble (graphe2 et
    mesures, par exemple) ne s'effacent donc plus l'avancement. Un verrou court (fichier exclusif) sépare les écritures."""
    os.makedirs(DOSSIER, exist_ok=True)
    parties = parties or _EN_COURS['parties'] or ()             # dans une étape : sa partie (décorateur « partie »)
    parties = [x for p in parties for x in (p(e) if callable(p) else [p])]
    if not parties:
        M.ecrire_json(F_ETAT, e)
        return
    chemins = [('etapes', p) if isinstance(p, str) else tuple(p) for p in parties]
    verrou = F_ETAT + '.verrou'
    pris = False
    for _ in range(200):                                        # 20 s au plus ; un verrou de plus de 60 s est abandonné
        try:
            os.close(os.open(verrou, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
            pris = True
            break
        except (FileExistsError, PermissionError):             # PermissionError : un autre est en train de l'effacer (Windows)
            try:
                if time.time() - os.path.getmtime(verrou) > 60:
                    os.remove(verrou)
                    continue
            except OSError:
                pass
            time.sleep(0.1)
    try:
        disque = lire_etat()
        if disque and disque.get('signature') == e.get('signature') and disque.get('D') == e.get('D'):
            for ch in chemins:
                src, dst = e, disque
                for cle in ch[:-1]:
                    src = src.get(cle, {}) if isinstance(src, dict) else {}
                    dst = dst.setdefault(cle, {})
                if ch[-1] in src:
                    v = src[ch[-1]]
                    if ch[0] == 'etapes' and len(ch) == 2 and isinstance(v, dict) and isinstance(dst.get(ch[-1]), dict):
                        v = dict(v, **{c: x for c, x in dst[ch[-1]].items() if c in ('rappel', 'rappel_partiel')})
                    dst[ch[-1]] = v                              # (le rappel est écrit à part par mesures2 : gardé)
                else:
                    dst.pop(ch[-1], None)
            miennes = {ch[1] for ch in chemins if ch[0] == 'etapes'}
            for nom, st in disque.get('etapes', {}).items():     # l'avancement des autres revient dans notre état
                if nom not in miennes:
                    e.setdefault('etapes', {})[nom] = st
            M.ecrire_json(F_ETAT, disque)
        elif disque:
            sys.exit('liens : etat.json décrit maintenant d\'autres codes : cette étape s\'arrête sans rien y écrire')
        else:
            M.ecrire_json(F_ETAT, e)
    finally:
        if pris:
            try:
                os.remove(verrou)
            except OSError:
                pass


def exiger(etat, nom, *avant):
    """Une étape ne part que si celles dont elle dépend sont finies dans CET état (donc pour ces codes)."""
    manque = [x for x in avant if not etat.get('etapes', {}).get(x, {}).get('fini')]
    if manque:
        sys.exit('liens : étape %s refusée — %s pas fini pour ces codes (lancer d\'abord --etapes %s)'
                 % (nom, ', '.join(manque), ','.join(manque)))


def creer(nom, dtype, forme):
    from numpy.lib.format import open_memmap
    return open_memmap(fichier(nom), mode='w+', dtype=dtype, shape=forme)


def ouvrir(nom, mode='r'):
    return np.load(fichier(nom), mmap_mode=mode)


def sauver(nom, a):
    np.save(fichier(nom) + '.tmp.npy', a)
    M.remplacer(fichier(nom) + '.tmp.npy', fichier(nom))


def plages(debuts, tailles):
    """Indices de plages [debut, debut + taille) mises bout à bout (numpy)."""
    tailles = np.asarray(tailles, dtype=np.int64)
    tot = int(tailles.sum())
    if tot == 0:
        return np.zeros(0, np.int64)
    cum = np.cumsum(tailles) - tailles
    return np.repeat(np.asarray(debuts, dtype=np.int64) - cum, tailles) + np.arange(tot, dtype=np.int64)


def largeur_bits(x):
    """Nombre de bits pour écrire x ≥ 0 (au moins 1) : exposant de frexp, exact pour x < 2**53."""
    return np.maximum(np.frexp(np.asarray(x, dtype=np.float64))[1], 1).astype(np.int64)


def decodeur(torch, red):
    e = torch.from_numpy(red.echelle).cuda()

    def dec(codes):
        t = torch.as_tensor(np.asarray(codes)).cuda(non_blocking=True) if not torch.is_tensor(codes) else codes.cuda()
        return torch.nn.functional.normalize(t.float() * e, dim=-1).half()
    return dec


def affecter(torch, X16, c16, bloc=None):
    """Groupe (centre le plus ressemblant) de chaque ligne de X16 ; rend (indices int64, ressemblances float32)."""
    n, C = X16.shape[0], c16.shape[0]
    bloc = bloc or int(2 ** max(8, min(13, math.floor(math.log2(2.5e8 / (C * 2))))))
    gi = torch.empty(n, dtype=torch.long, device='cuda')
    gv = torch.empty(n, dtype=torch.float32, device='cuda')
    for a in range(0, n, bloc):
        v, i = (X16[a:a + bloc] @ c16.T).max(1)
        gi[a:a + bloc], gv[a:a + bloc] = i, v.float()
    return gi, gv


class Affecteur:
    """Affectation à deux étages : le super-groupe le plus proche, puis le meilleur groupe parmi ceux des SUPER_VOISINS
    super-groupes les plus proches de celui-là. L'écart à l'affectation exacte est mesuré (etape ranger)."""

    def __init__(self, torch, p=8):
        self.torch = torch
        self.c16 = torch.from_numpy(ouvrir('groupe_centre')[:]).cuda().half()
        self.s16 = torch.from_numpy(ouvrir('super_centre')[:]).cuda().half()
        sd = ouvrir('super_debut')[:]
        S = len(sd) - 1
        p = min(p, S)
        sv = (self.s16 @ self.s16.T).topk(p, dim=1).indices.cpu().numpy()
        self.cand = []
        for s in range(S):
            ids = torch.from_numpy(plages(sd[sv[s]], np.diff(sd)[sv[s]])).cuda()
            self.cand.append((ids, self.c16[ids]))
        self.S = S

    def __call__(self, X16):
        torch = self.torch
        st, _ = affecter(torch, X16, self.s16)
        o = torch.argsort(st)
        b = np.concatenate([[0], np.cumsum(torch.bincount(st, minlength=self.S).cpu().numpy())])
        gi = torch.empty(X16.shape[0], dtype=torch.long, device='cuda')
        for s in range(self.S):
            if b[s + 1] == b[s]:
                continue
            ids, cen = self.cand[s]
            ch = max(256, (1 << 26) // max(1, len(ids)))
            for a in range(b[s], b[s + 1], ch):
                pts = o[a:min(b[s + 1], a + ch)]
                gi[pts] = ids[(X16[pts] @ cen.T).argmax(1)]
        return gi


def centre_defaut(torch, red):
    """Le centre de la carte (phrases de reglages.json) dans l'espace réduit, norme 1 (numpy float32)."""
    k = M.lire_poids(torch, M.F_CARTE)
    z = red.reduire(torch, k['centre'].float()[None, :])
    return torch.nn.functional.normalize(z, dim=-1)[0].numpy().astype(np.float32)


# ---------------------------------------------------------------- construction
def signature_oa():
    import hashlib
    ix = json.load(open(os.path.join(M.MOTEUR, 'oa', 'index.json'), encoding='utf-8'))
    fini = set(ix['faits']) == {f['k'] for f in ix['fichiers']}
    return hashlib.md5((ix['signature'] + '|%d' % ix['n']).encode()).hexdigest(), ix['n'], fini


BORNES = {'manifeste': 3000, 'mesures2': 6000}   # Mo de mémoire vive au plus : ces étapes parcourent tout l'index mappé, dont les pages restent sinon à leur compte


def borner(nom, a):
    """Avant une étape : sa borne de mémoire vive, ou celle de --memoire. Elle reste posée pour la suite du programme."""
    mo = getattr(a, 'memoire', None) or BORNES.get(nom)
    if mo:
        import liens_reels
        liens_reels.borner_memoire(mo)


def construire(a):
    voulues = a.etapes.split(',') if a.etapes else None
    if voulues and set(voulues) <= {'richesse', 'titres', 'mots', 'manifeste'}:   # étapes du processeur seul : pas de carte graphique
        etat = lire_etat()
        if etat is None or etat.get('signature') != signature_oa()[0]:
            sys.exit('liens : index absent ou construit pour d\'autres codes')
        for nom in voulues:
            t0 = time.time()
            borner(nom, a)
            {'richesse': etape_richesse, 'titres': etape_titres, 'mots': etape_mots, 'manifeste': etape_manifeste}[nom](None, etat, None, None, a)
            dire('liens : étape %s, %.0f s dans ce passage' % (nom, time.time() - t0))
        return
    import torch
    torch.backends.cuda.matmul.allow_fp16_reduced_precision_reduction = False
    if not torch.cuda.is_available():
        sys.exit('liens : la construction demande la carte graphique')
    os.makedirs(DOSSIER, exist_ok=True)
    red = M.Reduction()
    sig, n, fini = signature_oa()
    if not fini:
        sys.exit('liens : les codes oa ne sont pas finis (voir codes.log)')
    etat = lire_etat()
    if etat is None or etat.get('signature') != sig or etat.get('D') != red.D:
        taille = a.taille or TAILLE
        C = max(2, int(round(n / taille)))
        etat = {'signature': sig, 'n': n, 'D': red.D, 'C': C, 'K': K, 'sondes': a.sondes or SONDES, 'taille_visee': taille,
                'seuil_qualite': int(M.octet_cites(M.CITES_PISTE)), 'cites_piste': M.CITES_PISTE, 'etapes': {},
                'commence_le': time.strftime('%Y-%m-%d %H:%M:%S')}
        ecrire_etat(etat)
        dire('liens : nouvelle construction — %d publications, %d groupes (≈ %d points par groupe), K = %d, %d groupes sondés'
             % (n, C, taille, K, etat['sondes']))
    libre, _, _, total = M.memoire_gpu(torch)
    dire('liens : carte graphique libre %.2f Go sur %.2f ; RAM libre %.2f Go' % (libre / 1e9, total / 1e9, M.ram_libre() / 1e9))
    mm = {c: np.load(os.path.join(M.MOTEUR, 'oa', c + '.npy'), mmap_mode='r') for c in TRI + ['theme']}
    voulues = a.etapes.split(',') if a.etapes else ['kmeans', 'ranger', 'graphe', 'manifeste', 'couches', 'mesures']
    for nom in voulues:
        t0 = time.time()
        borner(nom, a)
        {'kmeans': etape_kmeans, 'ranger': etape_ranger, 'graphe': etape_graphe, 'couches': etape_couches,
         'mesures': etape_mesures, 'fiches': etape_fiches, 'latence': etape_latence, 'manifeste': etape_manifeste,
         'graphe2': etape_graphe2, 'mesures2': etape_mesures2, 'richesse': etape_richesse, 'titres': etape_titres,
         'mots': etape_mots}[nom](torch, etat, red, mm, a)
        dire('liens : étape %s, %.0f s dans ce passage' % (nom, time.time() - t0))


@partie('kmeans')
def etape_kmeans(torch, etat, red, mm, a):
    st = etat['etapes'].setdefault('kmeans', {})
    if st.get('fini'):
        return
    n, C = etat['n'], etat['C']
    F = torch.nn.functional
    dec = decodeur(torch, red)
    m = min(n, PAR_GROUPE_KM * C)
    t0 = time.time()
    L = 4096
    if m >= n - L:
        X = dec(np.asarray(mm['code'][:n]))
    else:
        rng = np.random.default_rng(7)
        blocs = np.sort(rng.choice(n // L, size=min(n // L, -(-m // L)), replace=False))
        X = torch.cat([dec(np.asarray(mm['code'][b * L:(b + 1) * L])) for b in blocs])
    m = X.shape[0]
    dire('kmeans : %d points d\'entraînement lus en %.0f s (%.2f Go sur la carte graphique)' % (m, time.time() - t0, m * 96 / 1e9))
    # k-moyennes à deux étages : S = √C super-groupes, puis dans chacun autant de groupes que sa part des points.
    # (Un seul étage coûte n × C produits par itération : ~10 s par million de points à C = 260 000, mesuré.)
    S = max(1, int(round(math.sqrt(C))))
    g = torch.Generator().manual_seed(11)

    def km(Xs, k, iters):
        ms = Xs.shape[0]
        cen = Xs[torch.randperm(ms, generator=g)[:k].cuda()].float()
        for _ in range(iters):
            gi, _ = affecter(torch, Xs, cen.half())
            som = torch.zeros_like(cen)
            for b in range(0, ms, 1 << 20):
                som.index_add_(0, gi[b:b + (1 << 20)], Xs[b:b + (1 << 20)].float())
            cnt = torch.bincount(gi, minlength=k)
            cen = torch.where(cnt[:, None] > 0, F.normalize(som, dim=-1), Xs[torch.randint(0, ms, (k,), device='cuda')].float())
        gi, gv = affecter(torch, Xs, cen.half())
        return cen, gi, gv
    t1 = time.time()
    sc, si, sv = km(X, S, a.iterations + 8)
    dire('kmeans : %d super-groupes, ressemblance moyenne au centre du super-groupe %.4f (%.1f s)' % (S, float(sv.mean()), time.time() - t1))
    z0 = torch.from_numpy(centre_defaut(torch, red)).cuda()
    cnt_s = torch.bincount(si, minlength=S).cpu().numpy()
    voulu = C * cnt_s / m
    k_s = np.floor(voulu).astype(np.int64)
    k_s[np.argsort(-(voulu - k_s))[:C - k_s.sum()]] += 1         # plus forts restes
    k_s = np.minimum(np.maximum(k_s, (cnt_s > 0).astype(np.int64)), cnt_s)
    ordre_s = [s for s in torch.argsort(-(sc @ z0)).cpu().numpy() if cnt_s[s] > 0]   # proches du centre d'abord
    o_pts = torch.argsort(si)
    bornes = np.concatenate([[0], np.cumsum(cnt_s)])
    centres_l, comptes_l, k_l, somme_v = [], [], [], 0.0
    for s in ordre_s:
        Xs = X[o_pts[bornes[s]:bornes[s + 1]]]
        cen, gi, gv = km(Xs, int(k_s[s]), a.iterations)
        o = torch.argsort(-(cen @ z0))
        rang = torch.argsort(o)
        centres_l.append(cen[o])
        comptes_l.append(torch.bincount(rang[gi], minlength=len(o)).cpu().numpy())
        k_l.append(len(o))
        somme_v += float(gv.sum())
    centres = torch.cat(centres_l)
    comptes = np.concatenate(comptes_l)
    C = etat['C'] = int(centres.shape[0])
    dire('kmeans : %d groupes, ressemblance moyenne au centre du groupe %.4f (%.1f s) ; plus gros ≈ %d points, %d vides à l\'entraînement'
         % (C, somme_v / m, time.time() - t1, int(comptes.max() * n / m), int((comptes == 0).sum())))
    sauver('groupe_centre', centres.cpu().numpy().astype(np.float32))
    sauver('super_centre', sc.cpu().numpy()[ordre_s].astype(np.float32))
    sauver('super_debut', np.concatenate([[0], np.cumsum(k_l)]).astype(np.int64))
    attendus = comptes * (n / m)
    seaux, cum = [0], 0.0                                        # seaux : tranches de groupes d'environ POINTS_SEAU points
    for c in range(C):
        cum += attendus[c]
        if cum >= POINTS_SEAU and c + 1 < C:
            seaux.append(c + 1)
            cum = 0.0
    seaux.append(C)
    st.update({'fini': True, 'super_groupes': len(ordre_s), 'seaux': seaux, 'points_entrainement': m, 'secondes': round(time.time() - t0, 1)})
    ecrire_etat(etat)
    dire('kmeans : fini — %d groupes, %d super-groupes, %d seaux' % (C, S, len(seaux) - 1))


def dtype_seau(D):
    return np.dtype([('code', 'i1', (D,)), ('d', '<u2'), ('cat', 'u1'), ('an', 'u1'), ('cites', 'u1'), ('theme', '<u2'),
                     ('ligne', '<u4'), ('groupe', '<u4')])


@partie('ranger')
def etape_ranger(torch, etat, red, mm, a):
    if etat['etapes'].get('ranger', {}).get('fini'):
        return
    exiger(etat, 'ranger', 'kmeans')
    st = etat['etapes'].setdefault('ranger', {'morceaux': 0, 'tailles': None, 'seaux_faits': []})
    n, C, D = etat['n'], etat['C'], etat['D']
    seaux = etat['etapes']['kmeans']['seaux']
    P = len(seaux) - 1
    rec_t = dtype_seau(D)
    f_seau = [TEMP + '_seau_%04d.bin' % b for b in range(P)]
    f_comptes = TEMP + '_comptes.npy'                            # (nom d'avant : une reprise commencée avant le 21/12/2026)

    def f_comptes_de(j):                                        # effectifs après j morceaux : un fichier par morceau, donc
        return TEMP + '_comptes_%d.npy' % j                     # une coupure entre effectifs et état ne compte rien deux fois

    def lire_comptes(j):
        return np.load(f_comptes_de(j) if os.path.exists(f_comptes_de(j)) else f_comptes)
    nb_morceaux = -(-n // MORCEAU)
    if st['morceaux'] < nb_morceaux:                             # A. affectation, écriture dans les seaux
        dec = decodeur(torch, red)
        aff = Affecteur(torch)
        if 'accord_exact' not in st:                            # écart à l'affectation exacte, sur 65 536 points
            t1 = time.time()
            X = dec(np.asarray(mm['code'][:min(n, 1 << 16)]))
            exact, _ = affecter(torch, X, aff.c16)
            torch.cuda.synchronize()
            t_ex = time.time() - t1
            t1 = time.time()
            approx = aff(X)
            torch.cuda.synchronize()
            st['accord_exact'] = round(float((exact == approx).float().mean()), 4)
            dire('ranger : affectation à deux étages = affectation exacte pour %.2f %% des points (%.2f s contre %.2f s pour %d points)'
                 % (100 * st['accord_exact'], time.time() - t1, t_ex, X.shape[0]))
        seau_de = np.repeat(np.arange(P, dtype=np.int64), np.diff(seaux))
        tailles = st['tailles'] or [0] * P
        fs = []
        for b in range(P):
            f = open(f_seau[b], 'r+b' if (os.path.exists(f_seau[b]) and st['morceaux']) else 'w+b')
            f.truncate(tailles[b])
            f.seek(tailles[b])
            fs.append(f)
        comptes = lire_comptes(st['morceaux']) if st['morceaux'] else np.zeros(C, np.int64)
        t0 = time.time()
        for j in range(st['morceaux'], nb_morceaux):
            a0, b0 = j * MORCEAU, min(n, (j + 1) * MORCEAU)
            code = np.asarray(mm['code'][a0:b0])
            gi = aff(dec(code))
            groupe = gi.cpu().numpy()
            rec = np.empty(b0 - a0, rec_t)
            rec['code'] = code
            for c in ('d', 'cat', 'an', 'cites', 'theme'):
                rec[c] = np.asarray(mm[c][a0:b0])
            rec['ligne'] = np.arange(a0, b0, dtype=np.uint32)
            rec['groupe'] = groupe
            s = seau_de[groupe]
            o = np.argsort(s, kind='stable')
            rec = rec[o]
            bornes = np.concatenate([[0], np.cumsum(np.bincount(s, minlength=P))])
            for b in range(P):
                if bornes[b + 1] > bornes[b]:
                    fs[b].write(rec[bornes[b]:bornes[b + 1]].tobytes())
            comptes += np.bincount(groupe, minlength=C)
            for f in fs:
                f.flush()
            np.save(f_comptes + '.tmp.npy', comptes)
            M.remplacer(f_comptes + '.tmp.npy', f_comptes_de(j + 1))
            st['tailles'] = [f.tell() for f in fs]
            st['morceaux'] = j + 1
            ecrire_etat(etat)
            for x in (f_comptes_de(j), f_comptes):
                if os.path.exists(x):
                    os.remove(x)
            if (j + 1) % 8 == 0 or j + 1 == nb_morceaux:
                dire('ranger : %d / %d lignes affectées (%.0f s dans ce passage)' % (b0, n, time.time() - t0))
        for f in fs:
            f.close()
    comptes = lire_comptes(nb_morceaux)
    debut = np.concatenate([[0], np.cumsum(comptes)]).astype(np.int64)
    assert debut[-1] == n, 'ranger : %d points affectés pour %d' % (debut[-1], n)
    sauver('groupe_debut', debut)
    neuf = not st['seaux_faits']                                # B. tri de chaque seau, statistiques des groupes
    T = len(json.load(open(M.F_THEMES, encoding='utf-8'))['noms'])
    cols = {'tri_code': ('i1', (n, D)), 'tri_d': ('<u2', (n,)), 'tri_cat': ('u1', (n,)), 'tri_an': ('u1', (n,)),
            'tri_cites': ('u1', (n,)), 'ordre': ('<u4', (n,)), 'groupe_nq': ('<u4', (C,)), 'groupe_cat': ('<u4', (C, 8)),
            'groupe_cat_q': ('<u4', (C, 8)), 'groupe_an': ('u1', (C, 3)), 'groupe_d': ('<u2', (C,)),
            'groupe_theme': ('<u2', (C,)), 'groupe_theme_part': ('u1', (C,)), 'groupe_reps': ('<u4', (C, NB_REPS))}
    t = {nom: (creer(nom, dt, forme) if neuf else ouvrir(nom, 'r+')) for nom, (dt, forme) in cols.items()}
    centres = ouvrir('groupe_centre')[:]
    sq = etat['seuil_qualite']
    t0 = time.time()
    for b in range(P):
        if b in st['seaux_faits']:
            continue
        c0, c1 = seaux[b], seaux[b + 1]
        p0, p1 = int(debut[c0]), int(debut[c1])
        r = np.fromfile(f_seau[b], dtype=rec_t) if p1 > p0 else np.zeros(0, rec_t)
        assert len(r) == p1 - p0, 'seau %d : %d points pour %d attendus' % (b, len(r), p1 - p0)
        q = r['cites'] >= sq
        r = r[np.lexsort((r['d'], ~q, r['groupe']))]
        q = r['cites'] >= sq
        t['tri_code'][p0:p1] = r['code']
        for c in ('d', 'cat', 'an', 'cites'):
            t['tri_' + c][p0:p1] = r[c]
        t['ordre'][p0:p1] = r['ligne']
        nl = c1 - c0
        g = r['groupe'].astype(np.int64) - c0
        nc = np.bincount(g, minlength=nl)
        deb = np.concatenate([[0], np.cumsum(nc)[:-1]])
        t['groupe_nq'][c0:c1] = np.bincount(g[q], minlength=nl)
        cat = r['cat'].astype(np.int64) & 7
        t['groupe_cat'][c0:c1] = np.bincount(g * 8 + cat, minlength=nl * 8).reshape(nl, 8)
        t['groupe_cat_q'][c0:c1] = np.bincount(g[q] * 8 + cat[q], minlength=nl * 8).reshape(nl, 8)
        t['groupe_d'][c0:c1] = np.round(np.bincount(g, weights=r['d'], minlength=nl) / np.maximum(nc, 1)).astype(np.uint16)
        th = np.bincount(g * T + r['theme'].astype(np.int64), minlength=nl * T).reshape(nl, T)
        th[:, 0] = 0
        t['groupe_theme'][c0:c1] = th.argmax(1)
        t['groupe_theme_part'][c0:c1] = np.round(255 * th.max(1) / np.maximum(nc, 1)).astype(np.uint8)
        an = r['an'].astype(np.int64)
        o = np.lexsort((an, g))
        n0 = np.bincount(g[an == 0], minlength=nl)
        nk = nc - n0
        qa = np.zeros((nl, 3), np.uint8)
        for j, f in enumerate((0.25, 0.5, 0.75)):
            pos = np.minimum(deb + n0 + np.floor(nk * f).astype(np.int64), deb + nc - 1)
            qa[:, j] = np.where(nk > 0, an[o[np.maximum(pos, 0)]] if len(o) else 0, 0)
        t['groupe_an'][c0:c1] = qa
        if len(r):                                               # représentants
            Z = torch.nn.functional.normalize(torch.from_numpy(r['code']).cuda().float() * torch.from_numpy(red.echelle).cuda(), dim=-1)
            sim = (Z * torch.from_numpy(centres[c0:c1]).cuda()[torch.from_numpy(g).cuda()]).sum(1).cpu().numpy()
            o2 = np.lexsort((sim, g))
            med = np.where(nc > 0, sim[o2[np.minimum(deb + nc // 2, len(r) - 1)]], 0)
            elig = sim >= med[g]
            o3 = np.lexsort((-sim, -r['cites'].astype(np.int64), ~elig, g))
            reps = np.full((nl, NB_REPS), 0xFFFFFFFF, np.uint32)
            for j in range(NB_REPS):
                ok = nc > j
                reps[ok, j] = r['ligne'][o3[deb[ok] + j]]
            t['groupe_reps'][c0:c1] = reps
        for x in t.values():
            x.flush()
        st['seaux_faits'].append(b)
        ecrire_etat(etat)
        if os.path.exists(f_seau[b]):
            os.remove(f_seau[b])
        if len(st['seaux_faits']) % 16 == 0 or len(st['seaux_faits']) == P:
            dire('ranger : %d / %d seaux triés (%.0f s)' % (len(st['seaux_faits']), P, time.time() - t0))
    del t
    ordre = ouvrir('ordre')                                     # rang : ligne d'origine -> position rangée
    rang = np.zeros(n, np.uint32)
    for a0 in range(0, n, 1 << 24):
        b0 = min(n, a0 + (1 << 24))
        rang[np.asarray(ordre[a0:b0])] = np.arange(a0, b0, dtype=np.uint32)
    sauver('rang', rang)
    del rang
    tq = ouvrir('groupe_nq')[:]
    st.update({'fini': True, 'qualite': int(tq.sum()), 'groupe_max': int(comptes.max()), 'groupe_median': int(np.median(comptes)),
               'groupes_vides': int((comptes == 0).sum())})
    ecrire_etat(etat)
    for x in [f_comptes] + [f_comptes_de(j) for j in range(nb_morceaux + 2)]:       # après « fini » : une reprise les relit
        if os.path.exists(x):
            os.remove(x)
    dire('ranger : fini — groupes : médiane %d points, plus gros %d, %d vides ; %d points qualité (citations ≥ %d)'
         % (st['groupe_median'], st['groupe_max'], st['groupes_vides'], st['qualite'], M.CITES_PISTE))


# ---------------------------------------------------------------- graphe : auto-jointure, format compact
def encoder(V):
    """V : (m, K) entiers ≥ 0 -> (largeurs (m,) uint8, octets concaténés). Valeurs triées, écarts, largeur commune par point."""
    V = np.sort(V.astype(np.int64), axis=1)
    E = V.copy()
    E[:, 1:] = np.diff(V, axis=1)
    E = E.astype('>u4')                                         # gros-boutiste : les bits d'un nombre dans l'ordre
    w = largeur_bits(E.max(1))
    kk = V.shape[1]
    tailles = (kk * w + 7) // 8
    debuts = np.concatenate([[0], np.cumsum(tailles)[:-1]])
    sortie = np.zeros(int(tailles.sum()), np.uint8)
    for x in np.unique(w):
        tous = np.flatnonzero(w == x)
        for a in range(0, len(tous), 1 << 15):                  # par paquets : tableaux intermédiaires petits
            sel = tous[a:a + (1 << 15)]
            bits = np.unpackbits(E[sel].view(np.uint8).reshape(len(sel), kk, 4), axis=2)[:, :, 32 - x:].reshape(len(sel), kk * x)
            paq = np.packbits(bits, axis=1)
            sortie[(debuts[sel][:, None] + np.arange(paq.shape[1])).ravel()] = paq.ravel()
    return w.astype(np.uint8), sortie


def decoder_octets(w, debuts, donnees, kk):
    """Inverse d'encoder pour des points de largeurs w, commençant aux octets « debuts » de « donnees »."""
    m = len(w)
    V = np.zeros((m, kk), np.int64)
    for x in np.unique(w):
        sel = np.flatnonzero(w == x)
        nb = (kk * int(x) + 7) // 8
        oct_ = np.asarray(donnees[(debuts[sel][:, None] + np.arange(nb)).ravel()]).reshape(len(sel), nb)
        bits = np.unpackbits(oct_, axis=1)[:, :kk * int(x)].reshape(len(sel), kk, int(x)).astype(np.int64)
        V[sel] = np.cumsum(bits @ (1 << np.arange(int(x) - 1, -1, -1)), axis=1)
    return V


@partie('graphe', ('sondes',))
def etape_graphe(torch, etat, red, mm, a):
    if etat['etapes'].get('graphe', {}).get('fini'):
        return
    exiger(etat, 'graphe', 'kmeans', 'ranger')
    st = etat['etapes'].setdefault('graphe', {'supers': 0, 'octets': 0})
    n, C, D, S_ = etat['n'], etat['C'], etat['D'], etat['sondes']
    if S_ > C:                                                  # très petit index : pas de groupe lu deux fois
        etat['sondes'] = S_ = C
        ecrire_etat(etat)
    debut = ouvrir('groupe_debut')[:]
    tailles = np.diff(debut)
    centres = torch.from_numpy(ouvrir('groupe_centre')[:]).cuda().half()
    super_debut = ouvrir('super_debut')[:]
    if not os.path.exists(fichier('groupe_voisins')) or st['supers'] == 0:
        t0 = time.time()                                        # groupes voisins : auto-jointure des centres
        gv = np.zeros((C, S_), np.int32)
        gs = np.zeros((C, S_), np.float16)
        for a0 in range(0, C, 4096):
            v, i = (centres[a0:a0 + 4096] @ centres.T).topk(min(S_, C), dim=1)
            gv[a0:a0 + 4096, :v.shape[1]], gs[a0:a0 + 4096, :v.shape[1]] = i.cpu().numpy(), v.cpu().numpy()
        moi = gv[:, 0] == np.arange(C)                          # lui-même en premier (égalités possibles)
        for c in np.flatnonzero(~moi):
            j = np.flatnonzero(gv[c] == c)
            j = j[0] if len(j) else S_ - 1
            gv[c, 1:j + 1], gv[c, 0] = gv[c, 0:j].copy(), c
        sauver('groupe_voisins', gv)
        sauver('groupe_sims', gs)
        dire('graphe : groupes voisins des %d groupes en %.1f s' % (C, time.time() - t0))
    gv = ouvrir('groupe_voisins')[:]
    if st['supers'] == 0:
        largeur = creer('graphe_largeur', np.uint8, (n,))
        liens = creer('groupe_liens', np.uint32, (C, S_))
        del largeur, liens
        open(fichier('graphe', '.bin'), 'wb').close()
    largeur = ouvrir('graphe_largeur', 'r+')
    liens = ouvrir('groupe_liens', 'r+')
    f_bin = open(fichier('graphe', '.bin'), 'r+b')
    f_bin.truncate(st['octets'])
    f_bin.seek(st['octets'])
    code = ouvrir('tri_code')
    dec = decodeur(torch, red)
    S = len(super_debut) - 1
    t0, pts, lus = time.time(), 0, 0
    parts = [0.0, 0.0, 0.0]                                     # lecture des codes, calcul, encodage
    budget = 1 << 26                                            # éléments de la matrice des scores par appel
    for s in range(st['supers'], S):
        ca, cb = int(super_debut[s]), int(super_debut[s + 1])
        p0, p1 = int(debut[ca]), int(debut[cb])
        if p1 == p0:
            st['supers'] = s + 1
            continue
        t1 = time.time()
        cand = gv[ca:cb]
        U = np.unique(cand)
        posU = np.zeros(C, np.int64)
        posU[U] = np.cumsum(tailles[U]) - tailles[U]
        buf = dec(code[plages(debut[U], tailles[U])])
        torch.cuda.synchronize()
        parts[0] += time.time() - t1
        t1 = time.time()
        lus += buf.shape[0]
        # indices des candidats de chaque groupe du super-groupe, bout à bout
        t_c = tailles[cand]                                     # (nc, S_)
        tot_c = t_c.sum(1)
        idx = torch.from_numpy(plages(posU[cand].ravel(), t_c.ravel())).cuda()
        dc = np.concatenate([[0], np.cumsum(tot_c)])
        sortie = torch.empty((p1 - p0, K), dtype=torch.int32, device='cuda')
        cpt = torch.zeros((cb - ca, S_), dtype=torch.long, device='cuda')
        moins_inf = float('-inf')
        for j, c in enumerate(range(ca, cb)):
            nc_ = int(tailles[c])
            if nc_ == 0:
                continue
            Xc = buf[idx[dc[j]:dc[j + 1]]]
            ntot = Xc.shape[0]
            kk = min(K, ntot - 1)
            cum = torch.from_numpy(np.cumsum(t_c[j])).cuda()
            q0 = int(posU[c])
            ch = max(1, budget // ntot)
            for r0 in range(0, nc_, ch):
                r1 = min(nc_, r0 + ch)
                Sc = buf[q0 + r0:q0 + r1] @ Xc.T
                Sc[:, r0:r1].diagonal().fill_(moins_inf)          # le point lui-même (son groupe est le premier candidat)
                if kk <= 0:
                    sortie[debut[c] - p0 + r0:debut[c] - p0 + r1] = 0
                    continue
                v, ind = Sc.topk(kk, dim=1)
                if kk < K:
                    ind = torch.cat([ind, ind[:, -1:].expand(-1, K - kk)], 1)
                sortie[debut[c] - p0 + r0:debut[c] - p0 + r1] = ind.int()
                cpt[j] += torch.bincount(torch.searchsorted(cum, ind[:, :kk].reshape(-1), right=True), minlength=S_)[:S_]
        V = sortie.cpu().numpy()
        parts[1] += time.time() - t1
        t1 = time.time()
        w, octets = encoder(V)
        parts[2] += time.time() - t1
        largeur[p0:p1] = w
        liens[ca:cb] = cpt.cpu().numpy().astype(np.uint32)
        f_bin.write(octets.tobytes())
        f_bin.flush()
        largeur.flush()
        liens.flush()
        st['supers'], st['octets'] = s + 1, f_bin.tell()
        ecrire_etat(etat)
        pts += p1 - p0
        if (s + 1) % 16 == 0 or s + 1 == S:
            dt = time.time() - t0
            dire('graphe : %d / %d super-groupes, %d points en %.0f s (%.0f points/s ; lecture %.0f s, calcul %.0f s, encodage %.0f s), '
                 'codes montés %.1f fois, %.2f octets par lien'
                 % (s + 1, S, pts, dt, pts / dt, parts[0], parts[1], parts[2], lus / max(pts, 1), st['octets'] / max(1, int(debut[cb]) * K)))
    f_bin.close()
    larg = ouvrir('graphe_largeur')                             # index des débuts : un par bloc de 64 points
    nb = -(-n // BLOC_GRAPHE)
    blocs = np.zeros(nb + 1, np.int64)
    acc = 0
    for a0 in range(0, n, BLOC_GRAPHE << 16):
        b0 = min(n, a0 + (BLOC_GRAPHE << 16))
        o = ((K * np.asarray(larg[a0:b0]).astype(np.int64) + 7) // 8)
        o = np.concatenate([o, np.zeros((-len(o)) % BLOC_GRAPHE, np.int64)]).reshape(-1, BLOC_GRAPHE).sum(1)
        blocs[a0 // BLOC_GRAPHE + 1:a0 // BLOC_GRAPHE + 1 + len(o)] = acc + np.cumsum(o)
        acc += int(o.sum())
    sauver('graphe_blocs', blocs)
    st.update({'fini': True, 'octets_par_lien': round(st['octets'] / (n * K), 4),
               'go': round((st['octets'] + n + blocs.nbytes) / 1e9, 3), 'secondes_dernier_passage': round(time.time() - t0, 1)})
    ecrire_etat(etat)
    dire('graphe : fini — %.3f Go (graphe.bin %.3f Go + largeurs %.3f Go + débuts %.3f Go), %.3f octets par lien '
         '(format naïf : 5 octets par lien, %.2f Go)' % (st['go'], st['octets'] / 1e9, n / 1e9, blocs.nbytes / 1e9,
                                                         st['octets_par_lien'], n * K * 5 / 1e9))


def blocs_graphe(nom_largeur, n):
    """Index des débuts dans le fichier du graphe : un par bloc de BLOC_GRAPHE points."""
    larg = ouvrir(nom_largeur)
    blocs = np.zeros(-(-n // BLOC_GRAPHE) + 1, np.int64)
    acc = 0
    for a0 in range(0, n, BLOC_GRAPHE << 16):
        b0 = min(n, a0 + (BLOC_GRAPHE << 16))
        o = ((K * np.asarray(larg[a0:b0]).astype(np.int64) + 7) // 8)
        o = np.concatenate([o, np.zeros((-len(o)) % BLOC_GRAPHE, np.int64)]).reshape(-1, BLOC_GRAPHE).sum(1)
        blocs[a0 // BLOC_GRAPHE + 1:a0 // BLOC_GRAPHE + 1 + len(o)] = acc + np.cumsum(o)
        acc += int(o.sum())
    return blocs


# ---------------------------------------------------------------- graphe, version 2 : candidats choisis par point
# Mesuré (300 points, données complètes) : candidats = les 32 groupes voisins du GROUPE du point (version 1) → rappel@16
# 0,83 ; les 32 groupes les plus proches du POINT → 0,970, pour autant de candidats. Version 2 : chaque groupe garde la
# liste de ses LISTE2 groupes voisins (groupe_voisins2, par ressemblance des centres, lui-même en premier) ; chaque point
# y prend ses CHOIX2 groupes les plus proches et cherche ses K voisins dans leurs points. Mesuré : avec une liste de 512,
# 0,85 groupe sur 32 du point en moyenne tombe hors de la liste, rappel ≥ 0,958 ; codage : indices dans la concaténation
# des groupes de la liste (même codage que graphe.bin), 1,84 octet par lien.
# Calcul : les paires (point, groupe choisi) sont triées par groupe ; les groupes de tailles voisines passent ensemble
# dans un produit par lots (bmm) ; chaque paire garde ses K meilleurs, puis chaque point garde les K meilleurs de ses
# CHOIX2 × K. Reprend par super-groupe.
LISTE2 = 512
CHOIX2 = 32


@partie(('etapes', 'graphe2', 'rappel'), ('etapes', 'graphe2', 'rappel_partiel'))
def etape_mesures2(torch, etat, red, mm, a, nb=1000):
    """Rappel du graphe version 2 (et de la version 1 sur les mêmes points) contre le balayage exact, sur des points
    tirés parmi les super-groupes déjà faits ; lecture des voisins. Graphe fini : rappel écrit dans l'état (vérifié)."""
    exiger(etat, 'mesures2', 'ranger', 'graphe')
    st = etat['etapes'].get('graphe2', {})
    if not st.get('supers'):
        sys.exit('mesures2 : graphe2 pas commencé')
    debut = ouvrir('groupe_debut')[:]
    sd = ouvrir('super_debut')[:]
    pmax = int(debut[sd[st['supers']]])
    if not st.get('fini'):
        sauver('graphe2_blocs', blocs_graphe('graphe2_largeur', etat['n']))
    rng = np.random.default_rng(5)
    P = np.sort(rng.choice(pmax, nb, replace=False))
    code = ouvrir('tri_code')
    dec = decodeur(torch, red)
    Zq = dec(code[P])
    mv = torch.full((nb, K + 1), -2.0, device='cuda')
    mi = torch.full((nb, K + 1), -1, dtype=torch.long, device='cuda')
    t0 = time.time()
    for a0 in range(0, etat['n'], 1 << 22):
        Zb = dec(code[a0:a0 + (1 << 22)])
        for b0 in range(0, Zb.shape[0], 1 << 18):
            v, i = (Zq @ Zb[b0:b0 + (1 << 18)].T).float().topk(K + 1, dim=1)
            v, i = torch.cat([mv, v], 1), torch.cat([mi, i + a0 + b0], 1)
            t = v.topk(K + 1, dim=1)
            mv, mi = t.values, i.gather(1, t.indices)
    ex = mi.cpu().numpy()
    t_ex = time.time() - t0
    res = {}
    for version in (1, 2):
        g = Graphe(en_ram=False, version=version)
        t0 = time.time()
        V = g.voisins(P)
        dt = (time.time() - t0) / nb
        r = [len(set(V[j].tolist()) & set([x for x in ex[j] if x != P[j]][:K])) / K for j in range(nb)]
        r1 = [float(ex[j][ex[j] != P[j]][0] in set(V[j].tolist())) for j in range(nb)]
        res[version] = (float(np.mean(r)), float(np.mean(r1)), dt)
    dire('mesures2 : %d points (super-groupes 0 à %d) : rappel@16 version 1 %.4f, version 2 %.4f ; du plus proche %.4f / %.4f ; '
         'lecture %.3f / %.3f ms par point (fichier mappé) ; balayage exact %.0f s'
         % (nb, st['supers'] - 1, res[1][0], res[2][0], res[1][1], res[2][1], res[1][2] * 1e3, res[2][2] * 1e3, t_ex))
    cle = 'rappel' if st.get('fini') else 'rappel_partiel'
    st[cle] = {'points': nb, 'rappel16_v1': round(res[1][0], 4), 'rappel16_v2': round(res[2][0], 4),
               'rappel1_v1': round(res[1][1], 4), 'rappel1_v2': round(res[2][1], 4), 'ms_par_point_v2': round(res[2][2] * 1e3, 3)}
    ecrire_etat(etat)
LOT2 = 1 << 25                  # éléments de la matrice des scores par lot
TRANCHE2 = 1 << 17              # points traités ensemble
LIMITE_U2 = 12_000_000          # points des groupes choisis gardés décodés sur la carte graphique (1,15 Go au plus)


@partie('graphe2')
def etape_graphe2(torch, etat, red, mm, a):
    if etat['etapes'].get('graphe2', {}).get('fini'):
        return
    exiger(etat, 'graphe2', 'kmeans', 'ranger')
    st = etat['etapes'].setdefault('graphe2', {'supers': 0, 'octets': 0, 'liste': LISTE2, 'choix': CHOIX2})
    n, C = etat['n'], etat['C']
    if st['liste'] > C:                                         # très petit index : liste réduite au nombre de groupes
        st['liste'] = C
        st['choix'] = min(st['choix'], C)
    V2, T2 = st['liste'], st['choix']
    debut = ouvrir('groupe_debut')[:]
    tailles = np.diff(debut)
    centres = torch.from_numpy(np.asarray(ouvrir('groupe_centre')[:])).cuda().half()
    sd = ouvrir('super_debut')[:]
    if st['supers'] == 0:
        t0 = time.time()
        gv2 = np.zeros((C, V2), np.int32)
        for a0 in range(0, C, 2048):
            gv2[a0:a0 + 2048] = (centres[a0:a0 + 2048] @ centres.T).topk(min(V2, C), dim=1).indices.cpu().numpy()
        for c in np.flatnonzero(gv2[:, 0] != np.arange(C)):       # lui-même en premier
            j = np.flatnonzero(gv2[c] == c)
            j = j[0] if len(j) else V2 - 1
            gv2[c, 1:j + 1], gv2[c, 0] = gv2[c, 0:j].copy(), c
        sauver('groupe_voisins2', gv2)
        x = creer('graphe2_largeur', np.uint8, (n,))
        del x
        open(fichier('graphe2', '.bin'), 'wb').close()
        dire('graphe2 : listes de %d groupes voisins en %.0f s' % (V2, time.time() - t0))
    gv2 = ouvrir('groupe_voisins2')                                 # mappé : seules les lignes utiles sont lues
    largeur = ouvrir('graphe2_largeur', 'r+')
    tranche = TRANCHE2 if M.ram_libre() > 6e9 else TRANCHE2 // 2   # RAM basse : tampons deux fois plus petits
    f_bin = open(fichier('graphe2', '.bin'), 'r+b')
    f_bin.truncate(st['octets'])
    f_bin.seek(st['octets'])
    code = ouvrir('tri_code')
    dec = decodeur(torch, red)
    tail_t = torch.from_numpy(tailles).cuda()
    deb_t = torch.from_numpy(debut).cuda()
    S = len(sd) - 1
    fin_s = S if not getattr(a, 'limite', None) else min(S, st['supers'] + a.limite)
    t0, pts, parts = time.time(), 0, [0.0, 0.0, 0.0, 0.0]          # choix, paires (bmm), fusion, encodage
    moins_inf = float('-inf')
    for s in range(st['supers'], fin_s):
        ca, cb = int(sd[s]), int(sd[s + 1])
        p0, p1 = int(debut[ca]), int(debut[cb])
        Vs = np.zeros((p1 - p0, K), np.int64)
        t1 = time.time()
        tranches = []                                             # 1. chaque point choisit ses T2 groupes dans la liste
        for q0 in range(p0, p1, tranche):
            q1 = min(p1, q0 + tranche)
            nt = q1 - q0
            Zt = dec(code[q0:q1])
            g_pt = np.searchsorted(debut, np.arange(q0, q1), 'right') - 1
            ug = np.unique(g_pt)
            loc = np.searchsorted(ug, g_pt)                       # rang du groupe du point parmi ceux de la tranche
            Lt = torch.from_numpy(np.asarray(gv2[ug])).cuda().long()   # (u, V2)
            slot = torch.empty((nt, T2), dtype=torch.int16, device='cuda')
            for j, c in enumerate(ug):
                r0 = max(q0, int(debut[c])) - q0
                r1 = min(q1, int(debut[c + 1])) - q0
                slot[r0:r1] = (Zt[r0:r1] @ centres[Lt[j]].T).topk(T2, dim=1).indices.short()
            tranches.append((q0, q1, ug, loc, slot))
        # codes des groupes choisis par les points du super-groupe : lus et décodés une fois (pas une fois par tranche)
        U = np.unique(np.concatenate([
            torch.unique(torch.from_numpy(np.asarray(gv2[ug])).cuda().long()[torch.from_numpy(loc).cuda()[:, None], slot.long()]).cpu().numpy()
            for q0, q1, ug, loc, slot in tranches]))
        posU = np.zeros(C, np.int64)
        posU[U] = np.cumsum(tailles[U]) - tailles[U]
        bufU = dec(code[plages(debut[U], tailles[U])]) if tailles[U].sum() <= LIMITE_U2 else None
        torch.cuda.synchronize()
        parts[0] += time.time() - t1
        for q0, q1, ug, loc, slot in tranches:
            nt = q1 - q0
            t1 = time.time()
            Zt = dec(code[q0:q1])
            Lt = torch.from_numpy(np.asarray(gv2[ug])).cuda().long()
            slot = slot.long()
            loc_t = torch.from_numpy(loc).cuda()
            choix = Lt[loc_t[:, None], slot]                      # (nt, T2) groupes
            gs = choix.reshape(-1)                                # 2. paires (point, groupe), triées par groupe
            o = torch.argsort(gs, stable=True)
            gs_o = gs[o]
            pt_o = o // T2
            ug2, cnt = torch.unique_consecutive(gs_o, return_counts=True)
            ugn, cntn = ug2.cpu().numpy(), cnt.cpu().numpy()
            dep = np.concatenate([[0], np.cumsum(cntn)])[:-1]
            sz = tailles[ugn]
            rmax = np.maximum(1, LOT2 // sz)                      # un gros groupe choisi par beaucoup : coupé en unités
            nu = -(-cntn // rmax)
            gi = np.repeat(np.arange(len(ugn)), nu)
            kk_u = np.arange(len(gi)) - np.repeat(np.cumsum(nu) - nu, nu)
            ugn, sz = ugn[gi], sz[gi]
            dep = dep[gi] + kk_u * rmax[gi]
            cntn = np.minimum(rmax[gi], cnt.cpu().numpy()[gi] - kk_u * rmax[gi])
            ordre_g = np.lexsort((sz, np.ceil(np.log2(cntn + 1))))    # lots de groupes semblables (paires, taille)
            buf_s = torch.full((nt * T2, K), moins_inf, dtype=torch.half, device='cuda')
            buf_p = torch.full((nt * T2, K), -1, dtype=torch.long, device='cuda')
            i0 = 0
            while i0 < len(ordre_g):
                i1 = i0 + 1
                Rm, Nm = int(cntn[ordre_g[i0]]), int(sz[ordre_g[i0]])
                while i1 < len(ordre_g):
                    r_, n_ = max(Rm, int(cntn[ordre_g[i1]])), max(Nm, int(sz[ordre_g[i1]]))
                    if (i1 - i0 + 1) * r_ * n_ > LOT2:
                        break
                    Rm, Nm, i1 = r_, n_, i1 + 1
                bi = ordre_g[i0:i1]
                B = len(bi)
                nb_, rb = sz[bi], cntn[bi]
                if bufU is not None:
                    X = bufU[torch.from_numpy(plages(posU[ugn[bi]], nb_)).cuda()]
                else:
                    X = dec(code[plages(debut[ugn[bi]], nb_)])
                bx = torch.from_numpy(np.repeat(np.arange(B), nb_)).cuda()
                cx = torch.from_numpy(plages(np.zeros(B, np.int64), nb_)).cuda()
                Xp = torch.zeros((B, Nm, X.shape[1]), dtype=X.dtype, device='cuda')
                Xp[bx, cx] = X
                pid = torch.from_numpy(plages(dep[bi], rb)).cuda()     # paires de ces groupes (dans l'ordre trié)
                br = torch.from_numpy(np.repeat(np.arange(B), rb)).cuda()
                cr = torch.from_numpy(plages(np.zeros(B, np.int64), rb)).cuda()
                qp = pt_o[pid]
                Qp = torch.zeros((B, Rm, X.shape[1]), dtype=X.dtype, device='cuda')
                Qp[br, cr] = Zt[qp]
                Sc = torch.bmm(Qp, Xp.transpose(1, 2))
                ntb = torch.from_numpy(nb_).cuda()
                Sc.masked_fill_(torch.arange(Nm, device='cuda')[None, None, :] >= ntb[:, None, None], moins_inf)
                gq = torch.from_numpy(ugn[bi]).cuda()[br]
                soi = (q0 + qp) - deb_t[gq]                       # le point lui-même, s'il est dans ce groupe
                dedans = (soi >= 0) & (soi < tail_t[gq])
                Sc[br[dedans], cr[dedans], soi[dedans]] = moins_inf
                kk = min(K, Nm)
                v, ix = Sc.topk(kk, dim=2)
                v, ix = v[br, cr], ix[br, cr]                     # (paires, kk)
                ligne = o[pid]                                    # = point × T2 + rang du choix
                buf_s[ligne, :kk] = v
                buf_p[ligne, :kk] = deb_t[gq][:, None] + ix
                i0 = i1
            torch.cuda.synchronize()
            parts[1] += time.time() - t1
            t1 = time.time()
            fs = buf_s.view(nt, T2 * K)                           # 3. chaque point : les K meilleurs de ses T2 × K
            v, ix = fs.float().topk(K, dim=1)
            pos = buf_p.view(nt, T2 * K).gather(1, ix)
            j = ix // K                                           # rang du choix d'où vient chaque voisin
            lsl = slot.gather(1, j)                               # place du groupe dans la liste du groupe du point
            cum = torch.cumsum(tail_t[Lt], dim=1) - tail_t[Lt]    # (u, V2) débuts des groupes de la liste, bout à bout
            gvois = Lt[loc_t[:, None], lsl]
            Vt = cum[loc_t[:, None], lsl] + (pos - deb_t[gvois])
            bon = torch.isfinite(v)
            Vt = torch.where(bon, Vt, Vt[:, :1])                  # moins de K candidats : on répète le premier
            Vs[q0 - p0:q1 - p0] = Vt.cpu().numpy()
            parts[2] += time.time() - t1
        t1 = time.time()
        w, octets = encoder(Vs)
        largeur[p0:p1] = w
        f_bin.write(octets.tobytes())
        f_bin.flush()
        largeur.flush()
        parts[3] += time.time() - t1
        st['supers'], st['octets'] = s + 1, f_bin.tell()
        ecrire_etat(etat)
        pts += p1 - p0
        if (s + 1) % 8 == 0 or s + 1 == fin_s:
            dt = time.time() - t0
            dire('graphe2 : %d / %d super-groupes, %d points en %.0f s (%.0f points/s ; choix %.0f s, produits %.0f s, fusion %.0f s, '
                 'codage %.0f s), %.3f octets par lien' % (s + 1, S, pts, dt, pts / dt, *parts, st['octets'] / max(1, p1 * K)))
    f_bin.close()
    if st['supers'] < S:
        return
    blocs = blocs_graphe('graphe2_largeur', n)
    sauver('graphe2_blocs', blocs)
    st.update({'fini': True, 'octets_par_lien': round(st['octets'] / (n * K), 4),
               'go': round((st['octets'] + n + blocs.nbytes + gv2.nbytes) / 1e9, 3)})
    ecrire_etat(etat)
    dire('graphe2 : fini — %.3f Go (graphe2.bin %.3f Go, largeurs %.3f, débuts %.3f, listes %.3f), %.3f octets par lien'
         % (st['go'], st['octets'] / 1e9, n / 1e9, blocs.nbytes / 1e9, gv2.nbytes / 1e9, st['octets_par_lien']))


class Graphe:
    """Lecture du graphe compact. en_ram : graphe.bin lu en mémoire (sinon fichier mappé). version 1 : candidats = les
    32 groupes voisins du groupe du point (groupe_voisins) ; version 2 : les LISTE2 groupes voisins (groupe_voisins2),
    dans lesquels chaque point a pris ses CHOIX2 plus proches (fichiers graphe2*). Même codage des voisins."""

    def __init__(self, en_ram=True, version=1):
        self.etat = lire_etat()
        self.version = version
        x = '' if version == 1 else str(version)
        self.K, self.n = self.etat['K'], self.etat['n']
        self.debut = ouvrir('groupe_debut')[:]
        self.tailles = np.diff(self.debut)
        self.gv = ouvrir('groupe_voisins')[:].astype(np.int64) if version == 1 else ouvrir('groupe_voisins' + x)[:]
        self.largeur = ouvrir('graphe%s_largeur' % x)[:] if en_ram else ouvrir('graphe%s_largeur' % x)
        self.blocs = ouvrir('graphe%s_blocs' % x)[:]
        f = fichier('graphe' + x, '.bin')
        # En RAM seulement s'il reste 12 Go pour les autres programmes : la recherche n'en a pas besoin (voisins --graphe,
        # chemin et parcours seulement), et en fichier mappé un point se lit en ~0,15 ms (mesuré, liens.log).
        if en_ram and M.ram_libre() < os.path.getsize(f) + 12e9:
            note('graphe : RAM libre insuffisante (%.1f Go) : lu en fichier mappé' % (M.ram_libre() / 1e9))
            en_ram = False
        self.en_ram = en_ram
        self.donnees = np.fromfile(f, dtype=np.uint8) if en_ram else np.memmap(f, dtype=np.uint8, mode='r')
        self.octets = os.path.getsize(f) + self.largeur.nbytes + self.blocs.nbytes + (self.gv.nbytes if version > 1 else 0)

    def groupe(self, P):
        return np.searchsorted(self.debut, P, 'right') - 1

    def voisins(self, P):
        """Positions rangées (m,) -> positions rangées de leurs K voisins (m, K), dans l'ordre croissant des positions."""
        P = np.asarray(P, dtype=np.int64)
        B = P // BLOC_GRAPHE
        dans = (B * BLOC_GRAPHE)[:, None] + np.arange(BLOC_GRAPHE)
        w = np.asarray(self.largeur[np.minimum(dans, self.n - 1)]).astype(np.int64)
        oc = (self.K * w + 7) // 8
        oc[dans >= self.n] = 0
        r = P - B * BLOC_GRAPHE
        avant = np.cumsum(oc, axis=1) - oc
        debuts = self.blocs[B] + avant[np.arange(len(P)), r]
        V = decoder_octets(w[np.arange(len(P)), r], debuts, self.donnees, self.K)
        c = self.groupe(P)
        cand = self.gv[c]                                      # (m, S)
        t = self.tailles[cand]
        cum = np.cumsum(t, axis=1)
        slot = (V[:, :, None] >= cum[:, None, :]).sum(-1)
        local = V - np.take_along_axis(cum - t, slot, 1)
        return self.debut[np.take_along_axis(cand, slot, 1)] + local


# ---------------------------------------------------------------- requêtes : l'index
POINTS_SONDES = 96000      # points éligibles lus par requête et par constellation, au moins (rappel mesuré : etape mesures).
# Mesuré sur 312 M (64 requêtes, 21/12/2026) : 24000 → rappel@20 0,876, 0,45 s par lot de 32 ; 48000 → 0,924, 0,27 s ;
# 96000 → 0,956, 0,41 s ; « ponts » (par constellation, d ≥ 0,5, citées ≥ 5) : 0,997 dans les trois cas, 16,6 / 6,0 / 4,9 s par lot de 32.
FACTEUR_K = 60             # … et au moins FACTEUR_K × k
SONDES_MAX = 8192          # groupes sondés au plus par requête et par constellation
POINTS_SONDES_CAT = 24000  # « par constellation » : la même chose pour chacune des 8 constellations
SONDES_MAX_CAT = 2048      # mesuré (32 requêtes, k=10, d ≥ 0,5, citées ≥ 5) : rappel 0,988 avec 2048 comme avec 8192 ;
# 0,13 s par requête quand les codes sont dans le cache du système, 1,3 s quand il faut les lire sur le disque (premier passage).
# 12000 points : 0,979, 0,09 s ; 6000 points et 1024 groupes : 0,963, 0,05 s.


def d_avant(chemin, *couches):
    """Fichier sans signature (d'avant le 21/12/2026 au soir) : est-il plus vieux que les codes de ces couches, donc fait pour d'autres ?"""
    for nom in couches:
        f = os.path.join(M.MOTEUR, nom, 'index.json')
        t = json.load(open(f, encoding='utf-8')).get('date') if os.path.exists(f) else None
        if t and os.path.getmtime(chemin) < time.mktime(time.strptime(t, '%Y-%m-%d %H:%M:%S')):
            return True
    return False


def pret():
    """L'index est-il construit et accordé aux codes actuels ? (raison sinon)"""
    e = lire_etat()
    if e is None:
        return False, 'pas d\'index (lancer « moteur.py liens »)'
    if not e['etapes'].get('ranger', {}).get('fini'):
        return False, 'index en construction (étape ranger)'
    sig, n, _ = signature_oa()
    if e['signature'] != sig:
        return False, 'index construit pour d\'autres codes : relancer « moteur.py liens »'
    if os.path.exists(F_MANIFESTE):
        v = json.load(open(F_MANIFESTE, encoding='utf-8')).get('version')
        if v not in VERSIONS_LUES:
            return False, 'format des liens en version %s, ce lecteur connaît les versions %s' % (v, VERSIONS_LUES)
    return True, ''


def numeros_w():
    """Le numéro W de chaque ligne de oa (mappé)."""
    return np.load(os.path.join(M.MOTEUR, 'oa', 'id.npy'), mmap_mode='r')


class Index:
    """Les groupes, les colonnes rangées, le graphe ; recherche par les groupes les plus proches."""

    def __init__(self, moteur):
        torch = moteur.torch
        self.torch, self.dev, self.cuda, self.red = torch, moteur.dev, moteur.cuda, moteur.red
        self.etat = lire_etat()
        self.C, self.K = self.etat['C'], self.etat['K']
        self.debut = ouvrir('groupe_debut')[:]
        self.tailles = np.diff(self.debut)
        self.nq = ouvrir('groupe_nq')[:].astype(np.int64)
        self.centres = ouvrir('groupe_centre')[:]
        self.cat = ouvrir('groupe_cat')[:].astype(np.int64)
        self.cat_q = ouvrir('groupe_cat_q')[:].astype(np.int64)
        self.appuis(np.rint(self.centres * np.float32(4096)) / np.float32(4096))
        self.tri = {c: ouvrir('tri_' + c) for c in TRI}
        self.richesse_lignes = None                             # facultatif (étape richesse) : colonne de plus, même rangement
        er = etat_richesse(self.etat)
        if er.get('fini') and ('rangement' not in er or er['rangement'] == empreinte_rangement()):   # rangé pour cet index
            self.tri['richesse'] = ouvrir('tri_richesse')
            self.richesse_lignes = ouvrir('richesse_lignes')
        self.ordre, self.rang = ouvrir('ordre'), ouvrir('rang')
        # Toute la couche oa dans l'ordre rangé, présentée comme une couche : le balayage complet lit les mêmes fichiers
        # que l'index, si bien qu'une seule copie des codes (15 Go) se dispute le cache du système, pas deux.
        self.rangee = M.Zone('oa', self.ordre, self.tri['code'])  # lignes d'origine : ordre (mappé, lu pour les seuls gagnants)
        self.rangee.mm.update({c: v for c, v in self.tri.items() if c != 'code'})
        self.gv = ouvrir('groupe_voisins')[:] if os.path.exists(fichier('groupe_voisins')) else None
        self.gs = ouvrir('groupe_sims')[:] if self.gv is not None else None
        self.graphe = None
        if self.etat['etapes'].get('graphe', {}).get('fini'):
            self.gl = ouvrir('groupe_liens')[:]
            g2 = self.etat['etapes'].get('graphe2', {})
            # version 2 dès qu'elle est finie ET vérifiée (rappel mesuré par mesures2) ; sinon la version 1
            self.graphe = Graphe(en_ram=moteur.service, version=2 if g2.get('fini') and g2.get('rappel') else 1)
        self.stats = {x: ouvrir('groupe_' + x) for x in ('an', 'd', 'theme', 'theme_part', 'reps')}
        self.fiches = None
        f_etat = fichier('etat_fiches', '.json')
        if os.path.exists(f_etat):
            ef = json.load(open(f_etat, encoding='utf-8'))
            if ef.get('fini') and ef.get('signature') == self.etat['signature']:
                self.fiches = Fiches()
        et = etat_titres(self.etat)                             # facultatif (étape titres) : titre exact -> publications
        self.titres = Titres(et) if et.get('fini') else None
        self.seuil_q = self.etat['seuil_qualite']
        self._etalon = None
        self.couches = {}
        for nom in ('sujets', 'moissons'):
            if os.path.exists(fichier(nom + '_voisins')) and couche_accordee(nom, self.etat):
                self.couches[nom] =(np.load(fichier(nom + '_voisins')), np.load(fichier(nom + '_groupe')))   # en RAM : fichier libre

    # ------------------------------------------------ sondage et rassemblement
    def appuis(self, centres):
        """Pour choisir les groupes : centres arrondis à 1/4096 (écart de ressemblance ≈ 1e-4) et effectifs, sur l'appareil. Avec une requête
        arrondie à 1/2048, chaque ressemblance est exacte en float32, donc toute machine choisit les mêmes groupes (voir sonder)."""
        t = lambda x: self.torch.from_numpy(np.ascontiguousarray(x)).to(self.dev)   # noqa: E731
        self.cg = t(centres)
        self.comptes = {('tout', None): t(self.tailles), ('qualite', None): t(self.nq),
                        **{('tout', g): t(self.cat[:, g]) for g in range(8)}, **{('qualite', g): t(self.cat_q[:, g]) for g in range(8)}}

    def groupes_vers(self, centre, smin):
        """Les groupes dont le centre ressemble au moins à smin à ce vecteur."""
        q = self.torch.as_tensor(np.rint(np.asarray(centre, dtype=np.float32) * np.float32(2048)) / np.float32(2048), device=self.cg.device)
        return np.flatnonzero((self.cg @ q >= smin).cpu().numpy())

    def zone(self, seuil):
        """(positions, codes) des publications à d ≤ seuil / 65535 : lecture de d en suite, codes par plages."""
        n, L = self.etat['n'], 1 << 24
        P = np.concatenate([a + np.flatnonzero(np.asarray(self.tri['d'][a:min(n, a + L)]) <= seuil) for a in range(0, n, L)]
                           or [np.zeros(0, np.int64)]).astype(np.int64)
        return P, np.asarray(self.tri['code'][P])

    def taille_de_zone(self, seuil):
        n, L = self.etat['n'], 1 << 24
        return sum(int((np.asarray(self.tri['d'][a:min(n, a + L)]) <= seuil).sum()) for a in range(0, n, L))

    def sonder(self, Qn, k, groupes, qualite, aussi=None, cats=None, facteur=1, detail=False):
        """Qn (m, D) requêtes normalisées ; groupes : liste de constellations (une liste par constellation, par cat) ou None ;
        cats : constellations gardées sans « par cat ». Rend les numéros des groupes à lire (union, triés).
        facteur : cible et nombre maximal de groupes multipliés (sonde élargie quand un filtre que les effectifs des groupes
        ne connaissent pas — d, années, richesse, autre centre — laisse trop peu de points lus éligibles).
        detail : rend aussi, par constellation sondée v, la liste des groupes de chaque requête (tableau (m,) d'objets)."""
        torch = self.torch
        if Qn.shape[0] > 16:                                    # par paquets de 16 requêtes (mémoire)
            parts = [self.sonder(Qn[a:a + 16], k, groupes, qualite, aussi, cats, facteur, detail) for a in range(0, Qn.shape[0], 16)]
            if not detail:
                return np.unique(np.concatenate(parts))
            return (np.unique(np.concatenate([p[0] for p in parts])),
                    [np.concatenate([p[1][v] for p in parts]) for v in range(len(parts[0][1]))])
        S = torch.round(Qn.float() * 2048) / 2048 @ self.cg.T     # multiples de 2^-23, sous 1 en valeur absolue : exacts
        if aussi is not None:
            S = torch.minimum(S, torch.round(aussi.float() * 2048) / 2048 @ self.cg.T)
        # entiers tous différents : la ressemblance, puis à égalité le plus petit numéro de groupe
        S = (S.double() * (1 << 23)).long() * (1 << 20) - torch.arange(self.C, device=S.device)
        cle = 'qualite' if qualite else 'tout'
        if groupes is not None:
            vecteurs = [self.comptes[(cle, g)] for g in groupes]
        elif cats:
            vecteurs = [sum(self.comptes[(cle, g)] for g in cats)]
        else:
            vecteurs = [self.comptes[(cle, None)]]
        cible = max(POINTS_SONDES if groupes is None else POINTS_SONDES_CAT, FACTEUR_K * k) * facteur
        nmax = min(self.C, (SONDES_MAX if groupes is None else SONDES_MAX_CAT) * facteur)
        pris, par_requete = [], []
        for cnt in vecteurs:
            Sg = S.masked_fill((cnt == 0)[None, :], -(1 << 62))
            v, ids = Sg.topk(nmax, dim=1)
            cc = cnt[ids]
            cum = torch.cumsum(cc, 1)
            garde = ((cum - cc) < cible) & (v > -(1 << 62))
            pris.append(ids[garde])
            if detail:
                i_np, g_np = ids.cpu().numpy(), garde.cpu().numpy()
                par = np.empty(len(i_np), dtype=object)
                par[:] = [i_np[q][g_np[q]] for q in range(len(i_np))]
                par_requete.append(par)
        union = torch.unique(torch.cat(pris)).cpu().numpy()
        return (union, par_requete) if detail else union

    def cible_sonde(self, k, par_cat):
        """Points éligibles visés par requête (et par constellation si par_cat) : ce que sonder vise avec facteur = 1."""
        return max(POINTS_SONDES_CAT if par_cat else POINTS_SONDES, FACTEUR_K * k)

    def rassembler(self, ids, qualite):
        """Les points des groupes ids (segment qualité seulement si qualite) en une zone prête pour Moteur.balayer."""
        torch = self.torch
        ids = np.sort(np.asarray(ids, dtype=np.int64))
        P = plages(self.debut[ids], self.nq[ids] if qualite else self.tailles[ids])
        z = M.Zone('oa', np.asarray(self.ordre[P]).astype(np.int64), np.asarray(self.tri['code'][P]))
        z.pos = P
        for c in ('d', 'cat', 'an', 'cites', 'richesse'):
            if c in self.tri:
                z.mm[c] = np.asarray(self.tri[c][P])
        if self.cuda and z.n:
            for c, v in z.mm.items():
                z.gpu[c] = torch.from_numpy(M.vue_signee(v)).cuda(non_blocking=True)
                z.res_n[c] = z.n
        return z

    # ------------------------------------------------ positions, groupes
    def position(self, lignes):
        return np.asarray(self.rang[np.asarray(lignes, dtype=np.int64)]).astype(np.int64)

    def groupe_de(self, lignes):
        return np.searchsorted(self.debut, self.position(lignes), 'right') - 1

    def vecteurs_positions(self, P):
        """Vecteurs réduits normalisés (torch, appareil) des points rangés P."""
        torch = self.torch
        C = torch.from_numpy(np.asarray(self.tri['code'][np.asarray(P, dtype=np.int64)])).to(self.dev)
        return self.red.decoder(torch, C)

    def voisins(self, ligne):
        """Les K voisins d'une publication (ligne d'origine), lus dans le graphe ; forces recalculées. [(force, ligne)]."""
        torch = self.torch
        p = int(self.rang[ligne])
        V = self.graphe.voisins(np.array([p]))[0]
        V = np.unique(V[V != p])
        Z = self.vecteurs_positions(np.concatenate([[p], V]))
        s = M.cosinus(Z[1:], Z[0]).cpu().numpy()
        lignes = np.asarray(self.ordre[V]).astype(np.int64)
        o = np.lexsort((self.numeros(lignes), -s))              # à force égale, le plus petit numéro W
        return [(float(s[j]), int(lignes[j])) for j in o]

    def numeros(self, lignes):
        return np.asarray(numeros_w()[lignes])

    def nom_groupe(self, g, titres=None):
        th = int(self.stats['theme'][g])
        return {'id': 'G%d' % g, 'theme': None, 'part_theme': round(int(self.stats['theme_part'][g]) / 255, 2), '_theme': th}

    # ------------------------------------------------ d par rapport à un autre centre
    def etalon(self):
        """Correspondance ressemblance au centre (codes) -> d de la carte, apprise sur 1 M de points pour le centre de
        la carte (quantiles), puis appliquée à tout autre centre. Gardée dans liens/etalon_d.npz."""
        if self._etalon is None:
            f = fichier('etalon_d', '.npz')
            sig = self.etat['signature']
            if os.path.exists(f):                               # fait pour d'autres codes : refait (sans signature : fichier
                with np.load(f) as z:                           # d'avant le 21/12/2026, gardé)
                    f_vieux = str(z['signature']) != sig if 'signature' in z.files else d_avant(f, 'oa')
            else:
                f_vieux = True
            if f_vieux:
                torch = self.torch
                n = self.etat['n']
                P = np.sort(np.random.default_rng(5).choice(n, min(n, 1 << 20), replace=False))
                Z = self.vecteurs_positions(P).float()
                z0 = torch.from_numpy(centre_defaut(torch, self.red)).to(self.dev)
                s = (Z @ z0).cpu().numpy()
                d = np.asarray(self.tri['d'][P]) / 65535
                q = np.linspace(0, 1, 1001)
                sq, dq = np.quantile(s, q), np.quantile(d, 1 - q)
                rho = float(np.corrcoef(np.argsort(np.argsort(s)), np.argsort(np.argsort(d)))[0, 1])
                err = float(np.mean(np.abs(np.interp(s, sq, dq) - d)))
                np.savez(f + '.tmp.npz', s=sq, d=dq, rho=rho, erreur=err, signature=np.array(sig))
                M.remplacer(f + '.tmp.npz', f)                  # n'apparaît que complet
                dire('étalon d : corrélation des rangs (ressemblance au centre par les codes, d de la carte) %.4f, '
                     'écart moyen |d estimé − d| %.4f' % (rho, err))
            with np.load(f) as z:                               # fermé aussitôt : le fichier reste remplaçable
                self._etalon = (z['s'], z['d'], float(z['rho']), float(z['erreur']))
        return self._etalon

    def d_de_sim(self, s):
        sq, dq, _, _ = self.etalon()
        return np.interp(s, sq, dq)

    def sim_de_d(self, d):
        sq, dq, _, _ = self.etalon()
        return float(np.interp(-d, -dq, sq))


# ---------------------------------------------------------------- fiches : titres et attributs exacts, sans relire les parquet
LIGNES_BLOC_FICHES = 1024
FICHE_T = np.dtype([('cites', '<i4'), ('annee', '<i2'), ('n', '<i4'), ('type', 'u1'), ('long', '<u2')])


@exclusif('fiches')
def etape_fiches(torch, etat, red, mm, a):
    """Titres, citations, année, exemplaires, type de chaque publication, par blocs de 1 024 lignes compressés (zstd),
    dans l'ordre des lignes de oa : fiches.bin + fiches_blocs.npy. Lire une fiche = décompresser un bloc (≈ 0,1 ms)
    au lieu d'un groupe de lignes d'un parquet (≈ 25 ms). N'a pas besoin de la carte graphique."""
    import concurrent.futures
    import pyarrow.parquet as pq
    import zstandard
    f_etat = fichier('etat_fiches', '.json')                    # état propre : l'étape tourne à côté des autres
    st = json.load(open(f_etat, encoding='utf-8')) if os.path.exists(f_etat) else {}
    if st.get('signature') != etat['signature']:
        st = {'signature': etat['signature'], 'fichiers': 0, 'octets': 0, 'blocs': [0]}
    if st.get('fini'):
        return
    ix = json.load(open(os.path.join(M.MOTEUR, 'oa', 'index.json'), encoding='utf-8'))
    fichiers = ix['fichiers']
    f_bin = fichier('fiches', '.bin')
    f = open(f_bin, 'r+b' if st['fichiers'] and os.path.exists(f_bin) else 'w+b')
    f.truncate(st['octets'])
    f.seek(st['octets'])
    t0 = time.time()

    def preparer(fi):
        t = pq.read_table(os.path.join(M.PLACES, fi['nom']), columns=['titre', 'cites', 'annee', 'n', 'type'])
        titres = [(x or '').encode('utf-8')[:65535] for x in t.column('titre').to_pylist()]
        att = np.zeros(len(titres), FICHE_T)
        att['cites'] = t.column('cites').to_numpy()
        att['annee'] = t.column('annee').to_numpy()
        att['n'] = t.column('n').to_numpy()
        att['type'] = t.column('type').to_numpy()
        att['long'] = [len(x) for x in titres]
        cz = zstandard.ZstdCompressor(level=6)
        blocs = []
        for b in range(0, len(titres), LIGNES_BLOC_FICHES):
            blocs.append(cz.compress(att[b:b + LIGNES_BLOC_FICHES].tobytes() + b''.join(titres[b:b + LIGNES_BLOC_FICHES])))
        return fi, blocs

    reste = fichiers[st['fichiers']:]
    brut = 0
    with concurrent.futures.ThreadPoolExecutor(a.fils if hasattr(a, 'fils') else 6) as ex:
        for j, (fi, blocs) in enumerate(ex.map(preparer, reste)):
            for b in blocs:
                f.write(b)
                st['blocs'].append(st['blocs'][-1] + len(b))
            f.flush()
            st['fichiers'] += 1
            st['octets'] = f.tell()
            if st['fichiers'] % 25 == 0 or st['fichiers'] == len(fichiers):
                M.ecrire_json(f_etat, st)
                dire('fiches : %d / %d fichiers, %.2f Go écrits (%.0f s)' % (st['fichiers'], len(fichiers), st['octets'] / 1e9, time.time() - t0))
    f.close()
    debut_bloc = np.zeros(len(fichiers) + 1, np.int64)           # premier bloc de chaque fichier
    debut_bloc[1:] = np.cumsum([-(-x['lignes'] // LIGNES_BLOC_FICHES) for x in fichiers])
    sauver('fiches_blocs', np.array(st['blocs'], np.int64))
    sauver('fiches_fichier_bloc', debut_bloc)
    st['blocs'] = []
    st.update({'fini': True, 'go': round(st['octets'] / 1e9, 3)})
    M.ecrire_json(f_etat, st)
    dire('fiches : fini, %.2f Go' % (st['octets'] / 1e9))


class Fiches:
    """Lecture des fiches compressées (titre, citations, année, exemplaires, type) d'une ligne de oa."""

    def __init__(self):
        import zstandard
        ix = json.load(open(os.path.join(M.MOTEUR, 'oa', 'index.json'), encoding='utf-8'))
        self.debuts = np.array([x['debut'] for x in ix['fichiers']], np.int64)
        self.noms = [x['nom'] for x in ix['fichiers']]
        self.lignes = np.array([x['lignes'] for x in ix['fichiers']], np.int64)
        self.blocs = ouvrir('fiches_blocs')[:]
        self.fb = ouvrir('fiches_fichier_bloc')[:]
        self.donnees = np.memmap(fichier('fiches', '.bin'), dtype=np.uint8, mode='r')
        self.dz = zstandard.ZstdDecompressor()
        self._cache = {}

    def bloc(self, b, nb):
        if b not in self._cache:
            brut = self.dz.decompress(self.donnees[self.blocs[b]:self.blocs[b + 1]].tobytes())
            att = np.frombuffer(brut[:nb * FICHE_T.itemsize], FICHE_T)
            pos = nb * FICHE_T.itemsize + np.concatenate([[0], np.cumsum(att['long'].astype(np.int64))])
            if len(self._cache) > 4096:
                self._cache.clear()
            self._cache[b] = (att, pos, brut)
        return self._cache[b]

    def lire(self, lignes):
        """lignes de oa -> {ligne: {titre, cites, annee, n, type, source, ligne_source}}"""
        sortie = {}
        for l in np.asarray(lignes, dtype=np.int64).tolist():
            fi = int(np.searchsorted(self.debuts, l, 'right') - 1)
            loc = l - int(self.debuts[fi])
            nb = min(LIGNES_BLOC_FICHES, int(self.lignes[fi]) - (loc // LIGNES_BLOC_FICHES) * LIGNES_BLOC_FICHES)
            att, pos, brut = self.bloc(int(self.fb[fi]) + loc // LIGNES_BLOC_FICHES, nb)
            j = loc % LIGNES_BLOC_FICHES
            sortie[l] = {'titre': brut[pos[j]:pos[j + 1]].decode('utf-8', 'replace'), 'cites': int(att['cites'][j]),
                         'annee': int(att['annee'][j]), 'n': int(att['n'][j]), 'type': int(att['type'][j]),
                         'source': self.noms[fi], 'ligne_source': loc}
        return sortie


# ---------------------------------------------------------------- richesse : ce que dit un titre
# Les codes viennent surtout des titres : un titre de trois mots sans contenu (« In War Time », « Breakdown ») ressemble
# à tout et remonte partout. Richesse d'un titre = son information en bits sous un modèle de mots simple :
#   Σ sur ses mots de log2(N / compte(mot)), N = nombre de mots de tous les titres, en laissant de côté les MOTS_VIDES
#   mots les plus fréquents (« the », « of », « time »… : mesurés, pas listés à la main), les mots d'une lettre et les
#   nombres. Un mot rare (« nowcasting ») vaut ~25 bits, un mot courant (« war ») ~13 ; « Convenience yields » passe,
#   « Changes over Time » non. Mots = suites de lettres, chiffres ou octets non ASCII, en minuscules, coupées ailleurs ;
#   comptés par empreinte de 64 bits rangée dans 2^26 cases (collisions possibles entre mots rares, sans effet notable).
# Octet par point : min(255, arrondi(2 × bits)), soit une demi-bit de résolution jusqu'à 127 bits.
# Deux calculs (compter_titres, richesse_titres) passent par titres.rs s'il a été compilé (titres_rust.py) ; sinon Python, mêmes octets.
# Fichiers : richesse_comptes.npy (u4, 2^26 : comptes des cases), tri_richesse.npy (u1, rangé comme tri_*),
# richesse_lignes.npy (u1, dans l'ordre des lignes de oa). Calculé sur le processeur depuis fiches.bin (étape fiches).
CASES_MOTS = 1 << 26
MOTS_VIDES = 300
_P_HACHE = 0x9E3779B97F4A7C15 | 1
_PUISS = [np.ones(1, np.uint64), np.ones(1, np.uint64)]           # P^i et P^-i, agrandis à la demande


def _puissances(n):
    if len(_PUISS[0]) < n:
        m = max(n, 2 * len(_PUISS[0]))
        inv = pow(_P_HACHE, -1, 1 << 64)
        with np.errstate(over='ignore'):
            for j, x in enumerate((_P_HACHE, inv)):                 # tout en uint64 (un passage par float64 perd les bits bas)
                f = np.full(m, x, dtype=np.uint64)
                f[0] = 1
                _PUISS[j] = np.cumprod(f, dtype=np.uint64)
    return _PUISS[0][:n], _PUISS[1][:n]


def mots_titres(octets, longs):
    """octets : titres UTF-8 bout à bout (uint8), longs : longueur de chacun. Rend (titre de chaque mot, case de chaque
    mot) pour les mots retenus (≥ 2 caractères, pas seulement des chiffres)."""
    b = octets.copy()
    maj = (b >= 65) & (b <= 90)
    b[maj] += 32
    chiffre = (b >= 48) & (b <= 57)
    mot = ((b >= 97) & (b <= 122)) | chiffre | (b >= 128)
    n = len(b)
    if n == 0:
        return np.zeros(0, np.int64), np.zeros(0, np.int64)
    debut_titre = np.zeros(n, bool)
    fins = np.cumsum(longs.astype(np.int64))
    debut_titre[(fins - longs)[longs > 0]] = True
    avant = np.concatenate([[False], mot[:-1]]) & ~debut_titre
    fin_titre = np.zeros(n, bool)
    fin_titre[fins[longs > 0] - 1] = True
    apres = np.concatenate([mot[1:], [False]]) & ~fin_titre
    s = np.flatnonzero(mot & ~avant)
    e = np.flatnonzero(mot & ~apres) + 1
    lg = e - s
    cc = np.concatenate([[0], np.cumsum(chiffre)])
    garde = (lg >= 2) & ((cc[e] - cc[s]) < lg)
    s, e = s[garde], e[garde]
    W, Wi = _puissances(n + 1)
    with np.errstate(over='ignore'):
        C = np.concatenate([[np.uint64(0)], np.cumsum(b.astype(np.uint64) * W[:n], dtype=np.uint64)])
        h = (C[e] - C[s]) * Wi[s] + (e - s).astype(np.uint64)
        h ^= h >> np.uint64(29)
        h *= np.uint64(0xBF58476D1CE4E5B9)
        h ^= h >> np.uint64(32)
    titre = np.searchsorted(fins, s, 'right')
    return titre, (h >> np.uint64(64 - 26)).astype(np.int64)


def titres_fichier(fiches, fi):
    """Titres d'un fichier de oa, lus dans fiches.bin : (octets bout à bout, longueurs)."""
    import zstandard
    dz = zstandard.ZstdDecompressor()                           # un par appel : un décompresseur ne se partage pas entre fils
    nb_l = int(fiches.lignes[fi])
    parts, longs = [], []
    for j, b in enumerate(range(int(fiches.fb[fi]), int(fiches.fb[fi + 1]))):
        nb = min(LIGNES_BLOC_FICHES, nb_l - j * LIGNES_BLOC_FICHES)
        brut = dz.decompress(fiches.donnees[fiches.blocs[b]:fiches.blocs[b + 1]].tobytes())
        att = np.frombuffer(brut[:nb * FICHE_T.itemsize], FICHE_T)
        longs.append(att['long'].astype(np.int64))
        parts.append(np.frombuffer(brut, np.uint8, offset=nb * FICHE_T.itemsize))
    if not parts:                                               # fichier sans publication gardée
        return np.zeros(0, np.uint8), np.zeros(0, np.int64)
    return np.concatenate(parts), np.concatenate(longs)


class Richesse:
    """Table des bits par case de mot ; richesse(titres) pour des textes quelconques (mêmes règles que l'étape)."""

    def __init__(self, comptes=None):
        c = ouvrir('richesse_comptes')[:] if comptes is None else comptes
        N = float(c.sum())
        self.bits = np.where(c > 0, np.log2(N / np.maximum(c, 1)), np.log2(N)).astype(np.float32)
        self.bits[np.argsort(c.astype(np.int64))[::-1][:MOTS_VIDES]] = 0   # (pas « -c » : c est non signé)

    def octets(self, titre_mot, case, nb_titres):
        s = np.bincount(titre_mot, weights=self.bits[case], minlength=nb_titres)
        return np.minimum(255, np.round(2 * s)).astype(np.uint8)

    def de_textes(self, textes):
        """[str] -> bits de chaque texte (float)."""
        bs = [t.encode('utf-8') for t in textes]
        o = np.frombuffer(b''.join(bs), np.uint8) if bs else np.zeros(0, np.uint8)
        t, c = mots_titres(o, np.array([len(x) for x in bs], np.int64))
        return np.bincount(t, weights=self.bits[c], minlength=len(textes))


SANS_ESPACES = re.compile('[\u0e00-\u0eff\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af]')   # écritures sans espaces : mots pas séparés
MOT_CONNU = 100                                                 # occurrences dans les titres à partir desquelles un mot est connu


class Mots:
    """Un texte est-il fait de mots que le corpus connaît ? Le score du meilleur voisin ne le dit pas : le corpus contient des
    milliers de titres sans aucun sens (« fldread.F90 »), et un texte vide de sens leur ressemble à 0,90 (22/12/2026).
    Règle : moins de 60 % de mots connus, ou moins de 2 mots porteurs de sens (connus, hors des 300 plus fréquents) dans un
    texte d'au moins 4 mots. Mesuré : signalés à tort, 0,5 % des 200 idées, 0,4 % des 270 demandes d'agents, 3,5 % des 1 000
    titres (langues rares, noms) ; à raison, 77 % des mots inventés, 68 % des codes, 43 % des suites de mots vides. Une suite
    de vrais mots sans lien entre eux passe (0,8 %) : aucun signal essayé ne la sépare à coup sûr."""

    def __init__(self, comptes=None):
        self.comptes = ouvrir('richesse_comptes') if comptes is None else comptes
        tete, self.total, self._bits = np.zeros(0, np.int64), 0, {}
        for a in range(0, len(self.comptes), 1 << 22):          # par morceaux : 256 Mo mappés
            c = np.asarray(self.comptes[a:a + (1 << 22)]).astype(np.int64)
            self.total += int(c.sum())
            c = np.concatenate([tete, c])
            tete = np.partition(c, -MOTS_VIDES)[-MOTS_VIDES:] if len(c) > MOTS_VIDES else c
        self.vide = int(tete.min())                             # compte du dernier des MOTS_VIDES mots les plus fréquents

    def bits(self, mot):
        """Information d'un mot (rare = beaucoup) ; 0 pour les MOTS_VIDES mots les plus fréquents."""
        if mot not in self._bits:
            if len(self._bits) > 1_000_000:                     # le service tourne des jours : la mémoire des mots reste bornée
                self._bits.clear()
            b = np.frombuffer(mot.encode('utf-8', 'ignore'), np.uint8)
            _, c = mots_titres(b, np.array([len(b)], np.int64))
            n = int(self.comptes[c[0]]) if len(c) else self.vide
            self._bits[mot] = 0.0 if n >= self.vide else float(np.log2(self.total / max(n, 1)))
        return self._bits[mot]

    def racines(self, texte):
        """{racine: bits} : mots en minuscules, sans le s du pluriel, réduits à leurs 6 premières lettres (prices = price,
        forecasting = forecast)."""
        r = {}
        for w in re.findall(r'[^\W_]+', texte.lower()):
            p = self.bits(w)
            if p:
                w = (w[:-1] if len(w) > 3 and w[-1] == 's' and w[-2] != 's' else w)[:6]
                r[w] = max(p, r.get(w, 0.0))
        return r

    def couverture(self, idee, titres):
        """Pour chaque titre, la part de l'information de l'idée (en bits) portée par ses mots : 1 = tous les mots de l'idée
        y sont. None si l'idée n'a aucun mot porteur ou ne se coupe pas en mots."""
        a = self.racines(idee)
        if not a or SANS_ESPACES.search(idee):
            return None
        tout = sum(a.values())
        return [sum(p for w, p in a.items() if w in b) / tout for b in map(self.racines, titres)]

    def juger(self, texte):
        """{'porteurs', 'connus' (part), 'douteux'} ; None si le texte ne se coupe pas en mots (chinois, japonais, thaï…)."""
        if SANS_ESPACES.search(texte):
            return None
        o = np.frombuffer(texte.encode('utf-8', 'ignore'), np.uint8)
        _, cases = mots_titres(o, np.array([len(o)], np.int64))
        n = np.asarray(self.comptes[np.unique(cases)]).astype(np.int64)
        porteurs = int(((n >= MOT_CONNU) & (n < self.vide)).sum())
        connus = float((n >= MOT_CONNU).mean()) if len(n) else 0.0
        return {'porteurs': porteurs, 'connus': round(connus, 2),
                'douteux': bool(connus < 0.6 or porteurs < 2 and (not porteurs or len(re.findall(r'[^\W_]+', texte)) >= 4))}


def compter_titres(octets, longs):
    """(cases des mots de ces titres, croissantes ; nombre de mots de chacune)."""
    if titres_rust.actif():
        return titres_rust.compter_titres(octets, longs, CASES_MOTS)
    return np.unique(mots_titres(octets, longs)[1], return_counts=True)


def richesse_titres(octets, longs, R):
    """Octet de richesse de chaque titre, R : Richesse."""
    if titres_rust.actif():
        return titres_rust.richesse_titres(octets, longs, R.bits)
    return R.octets(*mots_titres(octets, longs), len(longs))


def etat_richesse(etat):
    """État de l'étape richesse (fichier à part, accordé aux codes) ; {} si absente ou faite pour d'autres codes."""
    f = fichier('etat_richesse', '.json')
    st = json.load(open(f, encoding='utf-8')) if os.path.exists(f) else {}
    return st if st.get('signature') == etat['signature'] else {}


def empreinte_rangement():
    """Empreinte du rangement de l'index (débuts des groupes + un point sur 65 537 de « ordre ») : dit si tri_richesse
    a été rangé pour cet index-ci."""
    import hashlib
    o = ouvrir('ordre')
    return hashlib.md5(np.asarray(ouvrir('groupe_debut')[:]).tobytes() + np.asarray(o[::65537]).tobytes()
                       + np.asarray(o[-1:]).tobytes()).hexdigest()


def ranger_richesse(lignes, n):
    ordre = ouvrir('ordre')
    tri = creer('tri_richesse.tmp', np.uint8, (n,))              # n'apparaît que complet : l'ancien reste servi en attendant
    for p0 in range(0, n, 1 << 24):
        tri[p0:p0 + (1 << 24)] = lignes[np.asarray(ordre[p0:p0 + (1 << 24)])]
    tri.flush()
    del tri
    M.remplacer(fichier('tri_richesse.tmp'), fichier('tri_richesse'))


@exclusif('richesse')
def etape_richesse(torch, etat, red, mm, a):
    """Deux passages sur fiches.bin (processeur, a.fils fils) : comptes des mots, puis octet de richesse par ligne ;
    enfin rangé dans l'ordre de l'index (tri_richesse). Reprend par paquets de fichiers."""
    import concurrent.futures
    exiger(etat, 'richesse', 'kmeans', 'ranger')                 # le dernier temps range dans l'ordre de l'index
    st = etat_richesse(etat) or {'passe1': 0, 'passe2': 0, 'signature': etat['signature']}
    emp = empreinte_rangement()
    if st.get('fini') and st.get('rangement') == emp:
        return

    def ecrire_etat(_):                                         # état propre (l'étape tourne à côté des autres)
        M.ecrire_json(fichier('etat_richesse', '.json'), st)
    if st.get('fini') and 'rangement' not in st:                # état d'avant le 21/12/2026 au soir : contrôlé, puis seulement signé
        o = np.asarray(ouvrir('ordre')[::4097])
        if np.array_equal(ouvrir('tri_richesse')[::4097], ouvrir('richesse_lignes')[o]):
            st['rangement'] = emp
            ecrire_etat(etat)
            return
    if st.get('fini'):                                          # rangement refait depuis : seul le dernier temps est refait
        dire('richesse : l\'index a été rangé à nouveau, tri_richesse refait')
        n = etat['n']
        ranger_richesse(ouvrir('richesse_lignes'), n)
        st['rangement'] = emp
        ecrire_etat(etat)
        return
    fiches = Fiches()
    nf, n = len(fiches.noms), etat['n']
    fils = getattr(a, 'fils', 6) or 6
    t0 = time.time()
    dire('richesse : découpage en ' + titres_rust.version())
    if not titres_rust.actif():
        _puissances(80_000_000)                                 # avant les fils (le plus gros fichier : 68 Mo de titres)
    f_c = fichier('richesse_comptes')
    if st['passe1'] < nf:
        comptes = np.load(f_c) if st['passe1'] and os.path.exists(f_c) else None
        if comptes is not None and int(comptes.sum(dtype=np.int64)) != st.get('somme_comptes'):
            dire('richesse : comptes du disque en avance sur l\'état (coupé entre les deux) : comptes refaits depuis le début')
            comptes = None
        if comptes is None:
            comptes, st['passe1'] = np.zeros(CASES_MOTS, np.uint32), 0

        def p1(fi):
            return compter_titres(*titres_fichier(fiches, fi))
        with concurrent.futures.ThreadPoolExecutor(fils) as ex:
            for a0 in range(st['passe1'], nf, 100):
                for u, c in ex.map(p1, range(a0, min(nf, a0 + 100))):
                    comptes[u] += c.astype(np.uint32)
                sauver('richesse_comptes', comptes)
                st['passe1'] = min(nf, a0 + 100)
                st['somme_comptes'] = int(comptes.sum(dtype=np.int64))   # dit à quel passage le fichier correspond
                ecrire_etat(etat)
                dire('richesse : comptes des mots, %d / %d fichiers (%.0f s)' % (st['passe1'], nf, time.time() - t0))
        st['mots'] = int(comptes.sum(dtype=np.int64))
        st['cases_occupees'] = int((comptes > 0).sum())
        ecrire_etat(etat)
    R = Richesse()
    if st['passe2'] == 0:
        del_ = creer('richesse_lignes', np.uint8, (n,))
        del del_
    lignes = ouvrir('richesse_lignes', 'r+')

    def p2(fi):
        return fi, richesse_titres(*titres_fichier(fiches, fi), R)
    with concurrent.futures.ThreadPoolExecutor(fils) as ex:
        for a0 in range(st['passe2'], nf, 100):
            for fi, r in ex.map(p2, range(a0, min(nf, a0 + 100))):
                d0 = int(fiches.debuts[fi])
                lignes[d0:d0 + len(r)] = r
            lignes.flush()
            st['passe2'] = min(nf, a0 + 100)
            ecrire_etat(etat)
            dire('richesse : octets par publication, %d / %d fichiers (%.0f s)' % (st['passe2'], nf, time.time() - t0))
    ranger_richesse(lignes, n)
    r = np.asarray(lignes[::97])
    st.update({'fini': True, 'rangement': emp, 'quantiles_bits': {q: float(np.quantile(r, q / 100) / 2) for q in (1, 5, 10, 25, 50, 75)}})
    ecrire_etat(etat)
    dire('richesse : fini en %.0f s ; %d mots, %d cases occupées ; quantiles (bits) %s'
         % (time.time() - t0, st.get('mots', 0), st.get('cases_occupees', 0), st['quantiles_bits']))


# ---------------------------------------------------------------- titres exacts : retrouver une publication par son titre
# La recherche par le sens ne retrouve pas à coup sûr une publication par son titre (enquête du 22/12/2026, liens.log).
# Ici, une table : titre normalisé -> publications. Titre normalisé (titre_normal) = entités HTML décodées, balises
# courantes retirées (<i>, <sub>…), Unicode NFKD sans les signes combinants (accents), minuscules, puis seulement les
# lettres et les chiffres : ni espaces ni ponctuation. « Long‐Term Care: A Review » et « long term care – a review » ont
# la même clé ; une faute de frappe, un mot en plus ou un sous-titre absent changent la clé : rien n'est trouvé.
# Clé = empreinte de 64 bits du titre normalisé, dont 16 + B bits servent (2^B = nombre de seaux, n/4 environ) :
#   titres_debut.npy      uint32 (2^B + 1)  première entrée de chaque seau (seau = les B bits du haut de la clé)
#   titres_empreinte.npy  uint16 (m)        les 16 bits suivants, croissants dans un seau
#   titres_ligne.npy      uint32 (m)        ligne de oa ; à clé égale, les plus citées d'abord (octet cites), puis par ligne
# m = publications dont le titre a au moins une lettre ou un chiffre ; ~7 octets par publication. Deux titres différents
# partagent ces bits une fois sur 2^(16+B)/m demandes : le lecteur (moteur.py titre) relit les titres et compare.
# Calculé sur le processeur depuis fiches.bin (étape fiches) ; reprend par paquets de fichiers ; ~2 Go de mémoire.
LOT_TITRES = 1 << 20                                            # octets de titres calculés ensemble
_BALISES = re.compile(r'</?(?:i|b|u|em|strong|sub|sup|scp|tt|p|br|span|italic|bold|underline|title|inline-formula|(?:mml|jats):[a-z-]+)'
                      r'(?:\s[^<>]*)?/?>|<!\[CDATA\[|\]\]>', re.I)
_SANS_DECOMPOSITION = str.maketrans({'ø': 'o', 'ł': 'l', 'đ': 'd', 'ð': 'd', 'æ': 'ae', 'œ': 'oe', 'ı': 'i', 'þ': 'th'})
_PAS_ALNUM = re.compile(r'[\W_]+')


def titre_normal(titre):
    """Titre -> suite de lettres et de chiffres (règle ci-dessus) ; '' s'il n'en a aucun."""
    if '&' in titre:
        titre = html.unescape(titre)
    if '<' in titre:
        titre = _BALISES.sub('', titre)
    return _PAS_ALNUM.sub('', unicodedata.normalize('NFKD', titre).casefold().translate(_SANS_DECOMPOSITION))


def _empreintes(octets, longs):
    """Empreinte de 64 bits de chaque morceau (octets bout à bout, longueurs) ; 0 pour un morceau vide."""
    fins = np.cumsum(longs)
    debuts = fins - longs
    W, Wi = _puissances(len(octets) + 1)
    with np.errstate(over='ignore'):
        cum = np.concatenate([np.zeros(1, np.uint64), np.cumsum(octets.astype(np.uint64) * W[:len(octets)], dtype=np.uint64)])
        h = (cum[fins] - cum[debuts]) * Wi[debuts] + longs.astype(np.uint64) * np.uint64(0x9FB21C651E98DF25)
        for c in (0xFF51AFD7ED558CCD, 0xC4CEB9FE1A85EC53):      # mélange : chaque bit de la clé dépend de tout le titre
            h ^= h >> np.uint64(33)
            h *= np.uint64(c)
        h ^= h >> np.uint64(33)
    h[longs == 0] = 0
    return h


def cles_textes(textes):
    """[str] -> clés (uint64), par la définition ; 0 si le titre n'a ni lettre ni chiffre."""
    bs = [titre_normal(x).encode('utf-8', 'replace') for x in textes]
    return _empreintes(np.frombuffer(b''.join(bs), np.uint8), np.array([len(x) for x in bs], np.int64))


def cles_titres(octets, longs):
    """Mêmes clés que cles_textes pour des titres UTF-8 bout à bout (uint8) et leurs longueurs. Les titres en ASCII sans
    « & » ni « < » (deux sur trois) passent d'un seul coup ; les autres, un par un, par titre_normal."""
    longs = np.asarray(longs, np.int64)
    fins = np.cumsum(longs)
    sortie = np.zeros(len(longs), np.uint64)
    a = 0
    while a < len(longs):                                       # lots d'environ LOT_TITRES octets
        o0 = int(fins[a] - longs[a])
        z = max(a + 1, int(np.searchsorted(fins, o0 + LOT_TITRES, 'right')))
        b, lg = octets[o0:int(fins[z - 1])], longs[a:z]
        f = np.cumsum(lg)
        cum = np.concatenate([[0], np.cumsum((b >= 128) | (b == 38) | (b == 60))])
        a_part = np.flatnonzero(cum[f] > cum[f - lg])
        m = np.where((b >= 65) & (b <= 90), b + 32, b).astype(np.uint8)
        garde = ((m >= 97) & (m <= 122)) | ((m >= 48) & (m <= 57))
        cum = np.concatenate([[0], np.cumsum(garde)])
        h = _empreintes(m[garde], cum[f] - cum[f - lg])
        if len(a_part):
            brut = b.tobytes()
            h[a_part] = cles_textes([brut[f[i] - lg[i]:f[i]].decode('utf-8', 'replace') for i in a_part])
        sortie[a:z] = h
        a = z
    return sortie


_FICHES = {}


def _cles_fichier(fi):
    """Clés des titres d'un fichier de oa (travail d'un processus de l'étape titres)."""
    if DOSSIER not in _FICHES:
        _FICHES.clear()
        _FICHES[DOSSIER] = Fiches()
    return cles_titres(*titres_fichier(_FICHES[DOSSIER], fi))


def etat_titres(etat):
    """État de l'étape titres (fichier à part, accordé aux codes) ; {} si absente ou faite pour d'autres codes."""
    f = fichier('etat_titres', '.json')
    st = json.load(open(f, encoding='utf-8')) if os.path.exists(f) else {}
    return st if st.get('signature') == etat['signature'] else {}


@exclusif('titres')
def etape_titres(torch, etat, red, mm, a):
    """Table des titres exacts : 1. clé de chaque titre (a.fils processus), dans un fichier temporaire ; 2. rangement par
    clé, seau par seau. N'a besoin que des fiches : ni index, ni carte graphique."""
    import concurrent.futures
    from numpy.lib.format import open_memmap
    st = etat_titres(etat) or {'signature': etat['signature'], 'faits': 0}
    if st.get('fini'):
        return
    fi = fichier('etat_fiches', '.json')
    if not os.path.exists(fi) or not (lambda e: e.get('fini') and e.get('signature') == etat['signature'])(json.load(open(fi, encoding='utf-8'))):
        sys.exit('liens : étape titres refusée — fiches pas finies pour ces codes (lancer d\'abord --etapes fiches)')
    fiches = Fiches()
    n, nf = etat['n'], len(fiches.noms)
    t0 = time.time()
    f_cles = fichier('_titres_cles')                            # temporaire, retiré à la fin
    if not st['faits'] or not os.path.exists(f_cles):
        st['faits'] = 0
        open_memmap(f_cles, mode='w+', dtype=np.uint64, shape=(n,)).flush()
    cles = np.load(f_cles, mmap_mode='r+')
    fils = getattr(a, 'fils', 4) or 4
    with (concurrent.futures.ProcessPoolExecutor(fils) if fils > 1 else contextlib.nullcontext()) as ex:
        for a0 in range(st['faits'], nf, 100):
            lot = range(a0, min(nf, a0 + 100))
            for j, h in zip(lot, (ex.map if ex else map)(_cles_fichier, lot)):
                cles[int(fiches.debuts[j]):int(fiches.debuts[j]) + len(h)] = h
            cles.flush()
            st['faits'] = min(nf, a0 + 100)
            M.ecrire_json(fichier('etat_titres', '.json'), st)
            dire('titres : clés, %d / %d fichiers (%.0f s)' % (st['faits'], nf, time.time() - t0))
    del cles
    cles = np.load(f_cles)                                      # en mémoire : 8 octets par publication
    cites = np.load(os.path.join(M.MOTEUR, 'oa', 'cites.npy'), mmap_mode='r')[:n]
    m = int(np.count_nonzero(cles))
    B = max(1, int(math.log2(max(m, 8) / 4)))
    noms = {'titres_empreinte': np.uint16, 'titres_ligne': np.uint32}
    sorties = {x: creer(x + '.tmp', t, (m,)) for x, t in noms.items()}
    debut = np.zeros((1 << B) + 1, np.int64)
    pos, pb = 0, min(6, B)                                      # rangé par tranches : les pb bits du haut
    for p in range(1 << pb):
        L = np.flatnonzero((cles >> np.uint64(64 - pb)) == np.uint64(p))
        L = L[cles[L] != 0]
        k = cles[L] >> np.uint64(48 - B)                        # les B + 16 bits qui servent
        L = L[np.argsort((k << np.uint64(8)) | (255 - np.asarray(cites[L]).astype(np.uint64)), kind='stable')]
        k = cles[L] >> np.uint64(48 - B)
        sorties['titres_empreinte'][pos:pos + len(L)] = (k & np.uint64(0xFFFF)).astype(np.uint16)
        sorties['titres_ligne'][pos:pos + len(L)] = L.astype(np.uint32)
        seau = (k >> np.uint64(16)).astype(np.int64)
        d0 = p << (B - pb)
        debut[d0 + 1:d0 + 1 + (1 << (B - pb))] = pos + np.cumsum(np.bincount(seau - d0, minlength=1 << (B - pb)))
        pos += len(L)
    assert pos == m
    del cles
    for x in list(sorties):
        sorties[x].flush()
        del sorties[x]
        M.remplacer(fichier(x + '.tmp'), fichier(x))            # n'apparaît que complet
    sauver('titres_debut', debut.astype(np.uint32))
    st.update({'fini': True, 'bits_seaux': B, 'entrees': m, 'sans_cle': n - m,
               'octets': sum(os.path.getsize(fichier(x)) for x in TITRES),
               'empreintes': {x + '.npy': empreinte_fichier(fichier(x)) for x in TITRES}})
    M.ecrire_json(fichier('etat_titres', '.json'), st)
    os.remove(f_cles)
    dire('titres : fini en %.0f s dans ce passage ; %d publications rangées (%d sans lettre ni chiffre), 2^%d seaux, %.2f Go'
         % (time.time() - t0, m, n - m, B, st['octets'] / 1e9))


TITRES = ('titres_debut', 'titres_empreinte', 'titres_ligne')


class Titres:
    """Lecture de la table des titres exacts (fichiers mappés : deux lectures courtes par titre)."""

    def __init__(self, st):
        self.B, self.entrees, self.octets = st['bits_seaux'], st['entrees'], st['octets']
        self.debut, self.empreinte, self.ligne = (ouvrir(x) for x in TITRES)

    def lignes(self, cle, premieres=1):
        """Lignes de oa dont la clé de titre partage les bits gardés de cette clé, les plus citées d'abord (à vérifier en
        relisant le titre : voir plus haut) ; à égalité, le plus petit numéro W, du moins parmi les « premieres »."""
        cle = int(cle)
        if not cle:
            return np.zeros(0, np.int64)
        k = cle >> (48 - self.B)
        d, f = int(self.debut[k >> 16]), int(self.debut[(k >> 16) + 1])
        e = np.asarray(self.empreinte[d:f])
        x, y = (np.searchsorted(e, np.uint16(k & 0xFFFF), c) for c in ('left', 'right'))
        L = np.asarray(self.ligne[d + x:d + y]).astype(np.int64)
        if len(L) > 1:                                          # la table les range par ligne à égalité ; des milliers peuvent porter le même titre
            cites = np.load(os.path.join(M.MOTEUR, 'oa', 'cites.npy'), mmap_mode='r')
            fin = len(L) if len(L) <= premieres else bisect.bisect_right(L, -int(cites[L[premieres - 1]]), key=lambda l: -int(cites[l]))
            t = L[:fin]
            L[:fin] = t[np.lexsort((numeros_w()[t], -cites[t].astype(np.int64)))]
        return L


# ---------------------------------------------------------------- mots des titres : retrouver une publication par ses mots
# La recherche par le sens manque l'article dont le titre partage pourtant les mots rares de l'idée (« critical slowing down …
# financial crises » : au-delà du 1 000e). Mesuré le 22/12/2026 (_revue/_par_mots.py, un titre sur dix, rangs estimés), à 100 titres
# lus : 50 par le sens + 50 par les mots retrouvent 30 publications visées sur 95 reformulations libres, 100 par le sens 15.
# Index inversé : case de mot (mots_titres, 2^26 cases) -> lignes de oa dont le titre porte ce mot, sans les MOTS_VIDES plus
# fréquents (0 bit). Deux mots rares peuvent partager une case : le lecteur relit les titres qu'il rend.
#   mots_liste.bin    listes bout à bout, dans l'ordre des cases ; une liste = lignes croissantes, en écarts (le premier depuis 0),
#                     chacun sur 1 à 5 octets de 7 bits, poids faibles d'abord, bit du haut mis au dernier octet
#   mots_taille.npy   uint32 (2^26)          octets de la liste de chaque case (0 : mot absent ou vide)
#   mots_bloc.npy     int64 (2^26 / 256 + 1) octet de début de la liste de la première case de chaque bloc de 256 cases
#   mots_nombre.npy   uint8 (n)              mots de chaque titre (255 au plus), pour BM25
# Processeur seul, un fil, environ 1 Go ; reprend par paquets de titres puis par tranches de cases. Fichiers temporaires
# _mots_*.bin (~10 Go au plus), retirés un à un.
# Trois calculs (paires_titres, coder_paires, lire_morceau) passent par titres.rs s'il a été compilé (titres_rust.py) ; sinon Python, mêmes octets.
BLOC_MOTS = 256
MOTS = ('mots_liste.bin', 'mots_taille.npy', 'mots_bloc.npy', 'mots_nombre.npy')
PAQUET_MOTS = 20_000_000                                        # paires (mot, titre) rangées ensemble
PAS_CASES = 1 << 16                                             # une tranche commence à un multiple de ce nombre de cases
TRANCHE_MOTS = 15_000_000                                       # paires par tranche de cases, à la fusion


def mots_index(octets, longs):
    """mots_titres, où les signes de ponctuation Unicode (U+0080 à U+00BF ; U+2000 à U+203F : tirets, guillemets, espaces) séparent
    les mots comme ceux d'ASCII (« RISK‐NEUTRAL » = deux mots), et où les majuscules accentuées (À à Þ) sont mises en minuscules."""
    b = octets.copy()
    c3 = np.flatnonzero(b[:-1] == 0xC3) + 1
    c3 = c3[(b[c3] >= 0x80) & (b[c3] <= 0x9E) & (b[c3] != 0x97)]
    b[c3] += 32
    c2 = np.flatnonzero(b[:-1] == 0xC2)
    b[c2] = b[c2 + 1] = 32                                      # C2 80 à C2 BF : signes et espaces, aucune lettre sauf ª µ º
    e2 = np.flatnonzero((b[:-2] == 0xE2) & (b[1:-1] == 0x80)) if len(b) > 2 else np.zeros(0, np.int64)
    b[e2] = b[e2 + 1] = b[e2 + 2] = 32
    return mots_titres(b, longs)


def coder_ecarts(cases, lignes):
    """(case, ligne) croissants -> (octets, cases présentes, octets de chaque case) : voir le format plus haut."""
    neuf = np.ones(len(cases), bool)
    neuf[1:] = cases[1:] != cases[:-1]
    e = lignes.astype(np.int64)
    e[1:] -= np.where(neuf[1:], 0, lignes[:-1])
    lg = np.ones(len(e), np.int64)
    for j in range(1, 5):
        lg += e >= 1 << 7 * j
    fins = np.cumsum(lg)
    o = np.zeros(int(fins[-1]) if len(fins) else 0, np.uint8)
    for j in range(5):
        k = np.flatnonzero(lg > j)
        o[fins[k] - lg[k] + j] = (e[k] >> 7 * j) & 127
    o[fins - 1] |= 128
    d = np.flatnonzero(neuf)
    return o, cases[d], np.add.reduceat(lg, d) if len(d) else np.zeros(0, np.int64)


def lire_ecarts(o):
    """Octets d'une ou plusieurs listes bout à bout -> écarts (int64)."""
    fins = np.flatnonzero(o >= 128)
    if not len(fins):
        return np.zeros(0, np.int64)
    debuts = np.concatenate([[0], fins[:-1] + 1])
    rang = np.arange(len(o)) - np.repeat(debuts, fins - debuts + 1)
    return np.add.reduceat((o & 127).astype(np.int64) << 7 * rang, debuts)


def paires_titres(octets, longs, ligne, utile):
    """(nombre de mots de chaque titre, 255 au plus ; case << 32 | ligne pour chaque mot dont la case est utile, une fois par titre).
    ligne : celle du premier titre."""
    if titres_rust.actif():
        return titres_rust.paires_titres(octets, longs, ligne, utile)
    fins, nombre, k = np.cumsum(longs), np.zeros(len(longs), np.uint8), [np.zeros(0, np.uint64)]
    for i in range(0, len(longs), 50_000):                      # par morceaux : mots_titres prend ~50 octets par octet de titre
        l2 = longs[i:i + 50_000]
        t, c = mots_index(octets[int(fins[i] - longs[i]):int(fins[i + len(l2) - 1])], l2)
        nombre[i:i + len(l2)] = np.minimum(np.bincount(t, minlength=len(l2)), 255)
        g = utile[c]
        k.append(np.unique(c[g].astype(np.uint64) << np.uint64(32) | (t[g] + ligne + i).astype(np.uint64)))
    return nombre, np.concatenate(k)


def coder_paires(k):
    """(case << 32 | ligne) croissants -> (octets, cases présentes, octets de chaque case)."""
    if titres_rust.actif():
        return titres_rust.coder_paires(k)
    return coder_ecarts((k >> np.uint64(32)).astype(np.int64), (k & np.uint64(0xFFFFFFFF)).astype(np.int64))


def lire_morceau(c, tc, o):
    """L'inverse : cases (uint32), octets de chacune, listes bout à bout -> (case << 32 | ligne)."""
    if titres_rust.actif():
        return titres_rust.lire_morceau(c, tc, o)
    dernier = np.concatenate([[0], np.cumsum(o >= 128)])
    f1 = np.cumsum(tc.astype(np.int64))
    nb = dernier[f1] - dernier[f1 - tc]                         # lignes de chaque case
    x = np.cumsum(lire_ecarts(o))
    d = np.cumsum(nb) - nb
    x -= np.repeat(np.where(d > 0, x[d - 1], 0), nb)            # le premier écart d'une case part de 0
    return np.repeat(c, nb).astype(np.uint64) << np.uint64(32) | x.astype(np.uint64)


def etat_mots(etat):
    """État de l'étape mots (fichier à part, accordé aux codes) ; {} si absente ou faite pour d'autres codes."""
    f = fichier('etat_mots', '.json')
    st = json.load(open(f, encoding='utf-8')) if os.path.exists(f) else {}
    return st if st.get('signature') == etat['signature'] else {}


@exclusif('mots')
def etape_mots(torch, etat, red, mm, a):
    """Index inversé des mots des titres : 1. les paires (case, ligne) par paquets de titres, écrites par tranches de cases ;
    2. chaque tranche rangée et codée. N'a besoin que des fiches et des comptes de l'étape richesse."""
    from numpy.lib.format import open_memmap
    st = etat_mots(etat)
    if st.get('fini'):
        return
    if not os.path.exists(fichier('fiches', '.bin')) or not etat_richesse(etat).get('passe1') or etat_richesse(etat)['passe1'] < len(Fiches().noms):
        sys.exit('liens : étape mots refusée — il faut les fiches et les comptes des mots (--etapes fiches, puis richesse)')
    fiches, n, t0 = Fiches(), etat['n'], time.time()
    nf = len(fiches.noms)
    ecrire = lambda: M.ecrire_json(fichier('etat_mots', '.json'), st)   # noqa: E731
    comptes = ouvrir('richesse_comptes')
    if not st:
        vide = Mots(comptes).vide
        cum, tot, bornes = 0, 0, [0]
        for c0 in range(0, len(comptes), PAS_CASES):            # tranches de cases à peu près égales
            c = np.asarray(comptes[c0:c0 + PAS_CASES]).astype(np.int64)
            x = int(c[c < vide].sum())
            if cum and cum + x > TRANCHE_MOTS:
                bornes.append(c0)
                cum = 0
            cum, tot = cum + x, tot + x
        st.update({'signature': etat['signature'], 'vide': vide, 'bornes': bornes + [len(comptes)], 'fichiers': 0, 'tailles': [0] * len(bornes),
                   'tranches': 0, 'octets': 0, 'paires': 0, 'relues': 0})
        open_memmap(fichier('mots_nombre.tmp'), mode='w+', dtype=np.uint8, shape=(n,)).flush()
        open_memmap(fichier('mots_taille.tmp'), mode='w+', dtype=np.uint32, shape=(len(comptes),)).flush()
        ecrire()
        dire('mots : %d tranches de cases, %.2f milliards d\'occurrences au plus' % (len(bornes), tot / 1e9))
    dire('mots : découpage en ' + titres_rust.version())
    bornes, P = np.array(st['bornes'], np.int64), len(st['bornes']) - 1
    temp = lambda p: fichier('_mots_%03d' % p, '.bin')          # noqa: E731
    if st['fichiers'] < nf:                                     # 1. lecture des titres
        for p in range(P):                                      # coupé entre deux : on revient à ce que dit l'état
            with open(temp(p), 'ab') as f:
                f.truncate(st['tailles'][p])
        nombre = open_memmap(fichier('mots_nombre.tmp'), mode='r+')
        utile = np.zeros(len(comptes), bool)
        for c0 in range(0, len(comptes), 1 << 22):
            c = np.asarray(comptes[c0:c0 + (1 << 22)])
            utile[c0:c0 + (1 << 22)] = c < st['vide']
        attente, nb = [], 0
        for fi in range(st['fichiers'], nf):
            o, lg = titres_fichier(fiches, fi)
            d0 = int(fiches.debuts[fi])
            nombre[d0:d0 + len(lg)], k = paires_titres(o, lg, d0, utile)
            attente.append(k)
            nb += len(k)
            if nb >= PAQUET_MOTS or fi == nf - 1:
                k = np.concatenate(attente)
                attente, nb = [], 0
                k.sort()
                coupes = np.searchsorted(k, bornes.astype(np.uint64) << np.uint64(32))
                for p in range(P):                              # un morceau : [cases, octets], cases, octets par case, listes
                    s = slice(int(coupes[p]), int(coupes[p + 1]))
                    if s.stop > s.start:
                        o2, c2, t2 = coder_paires(k[s])
                        with open(temp(p), 'ab') as f:
                            np.array([len(c2), len(o2)], np.int64).tofile(f)
                            c2.astype(np.uint32).tofile(f)
                            t2.astype(np.uint32).tofile(f)
                            o2.tofile(f)
                nombre.flush()
                st.update({'fichiers': fi + 1, 'tailles': [os.path.getsize(temp(p)) for p in range(P)], 'paires': st['paires'] + len(k)})
                ecrire()
                dire('mots : titres, %d / %d fichiers, %.2f milliards de paires, %.1f Go temporaires (%.0f s)'
                     % (fi + 1, nf, st['paires'] / 1e9, sum(st['tailles']) / 1e9, time.time() - t0))
        del nombre, utile
    taille = open_memmap(fichier('mots_taille.tmp'), mode='r+')
    with open(fichier('mots_liste.tmp', '.bin'), 'ab') as sortie:   # 2. fusion, tranche par tranche
        sortie.truncate(st['octets'])
        for p in range(st['tranches'], P):
            ks = [np.zeros(0, np.uint64)]
            with open(temp(p), 'rb') as f:
                while len(e := np.fromfile(f, np.int64, 2)):
                    c = np.fromfile(f, np.uint32, int(e[0]))
                    tc = np.fromfile(f, np.uint32, int(e[0]))
                    ks.append(lire_morceau(c, tc, np.fromfile(f, np.uint8, int(e[1]))))
            c0, c1 = int(bornes[p]), int(bornes[p + 1])
            k = np.concatenate(ks)
            ks = None
            k.sort()
            o, c, tc = coder_paires(k)
            del k
            x = np.zeros(c1 - c0, np.uint32)
            x[c - c0] = tc
            taille[c0:c1] = x
            taille.flush()
            o.tofile(sortie)
            sortie.flush()
            os.fsync(sortie.fileno())
            st.update({'tranches': p + 1, 'octets': st['octets'] + len(o), 'relues': st['relues'] + int((o >= 128).sum())})
            ecrire()
            os.remove(temp(p))
            if p % 10 == 9 or p == P - 1:
                dire('mots : listes, %d / %d tranches, %.2f Go (%.0f s)' % (p + 1, P, st['octets'] / 1e9, time.time() - t0))
    if st['relues'] != st['paires']:
        sys.exit('liens : étape mots, %d paires écrites et %d relues : effacer etat_mots.json et recommencer' % (st['paires'], st['relues']))
    bloc = np.zeros(len(taille) // BLOC_MOTS + 1, np.int64)
    for i in range(0, len(taille), 1 << 22):
        x = np.asarray(taille[i:i + (1 << 22)]).astype(np.int64).reshape(-1, BLOC_MOTS).sum(1)
        bloc[i // BLOC_MOTS + 1:i // BLOC_MOTS + 1 + len(x)] = x
    bloc = np.cumsum(bloc)
    assert bloc[-1] == st['octets'] == os.path.getsize(fichier('mots_liste.tmp', '.bin'))
    del taille
    M.remplacer(fichier('mots_liste.tmp', '.bin'), fichier('mots_liste', '.bin'))   # n'apparaissent que complets
    for x in ('mots_taille', 'mots_nombre'):
        M.remplacer(fichier(x + '.tmp'), fichier(x))
    sauver('mots_bloc', bloc)
    st.update({'fini': True, 'octets_total': sum(os.path.getsize(fichier(x, '')) for x in MOTS),
               'empreintes': {x: empreinte_fichier(fichier(x, '')) for x in MOTS}})
    ecrire()
    for p in range(P):
        with contextlib.suppress(FileNotFoundError):            # coupé entre l'état et l'effacement
            os.remove(temp(p))
    dire('mots : fini en %.0f s dans ce passage ; %.2f milliards de paires, %.2f Go' % (time.time() - t0, st['paires'] / 1e9, st['octets_total'] / 1e9))


def singulier(w):
    """Sans le s du pluriel (prices = price ; « 1800s » reste : un nombre n'est pas un mot de l'index)."""
    return w[:-1] if len(w) > 3 and w[-1] == 's' and w[-2] != 's' and not w[:-1].isdigit() else w


UN_PEU = 1 + 1e-6                               # les sommes de poids sont en float32 : de quoi rester au-dessus de la vraie note
PREMIERS_MOTS = 2000                            # titres notés d'abord ; ensuite quatre fois plus à chaque tour


class IndexMots:
    """Lecture de l'index des mots : les titres qui partagent le plus de mots avec un texte, notés par BM25 (k1 1,2, b 0,75, un mot
    répété ne compte qu'une fois, poids d'un mot = ses bits). Pluriel en s réuni au singulier ; aucune autre racine."""
    MOYENNE = 11.0                                              # mots d'un titre moyen

    def __init__(self, mots, fiches):
        self.taille, self.bloc, self.nombre = (ouvrir(x) for x in ('mots_taille', 'mots_bloc', 'mots_nombre'))
        self.liste = np.memmap(fichier('mots_liste', '.bin'), np.uint8, 'r')
        self.mots, self.fiches = mots, fiches
        self.numero = numeros_w()

    def lignes(self, case):
        """Lignes de oa (croissantes) dont le titre porte un mot de cette case."""
        b = case // BLOC_MOTS
        t = np.asarray(self.taille[b * BLOC_MOTS:case + 1]).astype(np.int64)
        d = int(self.bloc[b]) + int(t[:-1].sum())
        return np.cumsum(lire_ecarts(np.asarray(self.liste[d:d + int(t[-1])])))

    @staticmethod
    def decouper(texte):
        """Mots d'un texte comme l'index les voit, en minuscules."""
        return {w for w in re.findall(r'[^\W_]+', texte.lower()) if len(w.encode('utf-8')) >= 2 and not w.isdigit()}

    def termes(self, texte):
        """{mot au singulier: (poids en bits, [cases de ses formes], {formes})}. Le poids est celui de la forme la plus courante ; si
        elle est vide (« of », « system »), le mot est laissé de côté sous toutes ses formes (« ofs » vaudrait 25 bits)."""
        r = {}
        for w in sorted({singulier(w) for w in self.decouper(texte)}):
            formes = [(self.mots.bits(f), case_mot(f), f) for f in (w, w + 's')]
            if min(formes)[0] > 0 and any(self.taille[c] for _, c, _ in formes):
                r[w] = (min(formes)[0], sorted({c for _, c, _ in formes}), {f for _, _, f in formes})
        return r

    def facteur(self, nb):
        return 2.2 / (1 + 1.2 * (0.25 + 0.75 * np.asarray(nb, np.float64) / self.MOYENNE))

    def chercher(self, texte, k, garde=None, tard=None):
        """Les k titres les mieux notés : [(note, part des mots de l'idée, ligne)] ; garde(lignes) -> bool par ligne : filtres. tard : pareil, pour un
        filtre cher à lire, demandé seulement aux titres en tête. Exact : les k premiers de tous les titres gardés ; à égalité, le plus petit numéro W."""
        T = self.termes(texte)
        if not T:
            return []
        L, P = [], []
        for p, cases, _ in T.values():
            x = [self.lignes(c) for c in cases]
            x = np.unique(np.concatenate(x)) if len(x) > 1 else x[0]
            L.append(x)
            P.append(np.full(len(x), p, np.float32))
        L, P = np.concatenate(L), np.concatenate(P)
        o = np.argsort(L, kind='stable')
        L, P = L[o], P[o]
        d = np.flatnonzero(np.concatenate([[True], L[1:] != L[:-1]]))
        L, S = L[d], np.add.reduceat(P.astype(np.float64), d)
        haut, tous = self.facteur(1), sum(p for p, _, _ in T.values())
        ordre = np.argsort(-S, kind='stable')
        fait, bons, m = 0, [], max(PREMIERS_MOTS, 20 * k)
        while fait < len(ordre):                                # par sommes décroissantes, jusqu'à ce que rien ne puisse plus entrer
            i = np.sort(ordre[fait:fait + m])
            fait, m = fait + m, 4 * m
            if garde is not None:
                i = i[garde(L[i])]
            bons += zip((-S[i] * self.facteur(self.nombre[L[i]]) * UN_PEU).tolist(), L[i].tolist())      # au moins la vraie note, malgré les arrondis
            bons = self.relire(T, bons, k, tard)
            if len(bons) >= k and fait < len(ordre) and S[ordre[fait]] * haut * UN_PEU < -bons[k - 1][0]:
                break
        return [(-x[0], x[3] / tous, x[2]) for x in bons[:k]]

    def prevenir(self, lignes):
        """Ces titres seront sans doute relus (portable.MotsEdition les fait venir ensemble)."""

    def relire(self, T, bons, k, tard=None):
        """Notes refaites sur les vrais titres pour les premiers de la liste (deux mots peuvent partager une case) : la note ne peut
        que baisser ; on s'arrête quand k titres relus passent devant tous les autres. À note égale, le plus petit numéro W passe devant :
        les numéros ne sont lus que pour les titres de la note en cours. Une ligne : (−note, numéro W ou −1, ligne, part des mots ou None)."""
        import heapq
        tas, sortie, juges = [x if len(x) == 4 else (x[0], -1, x[1], None) for x in bons], [], {}
        heapq.heapify(tas)
        while tas and len(sortie) < k:
            sans = []
            while tas and tas[0][1] < 0 and (not sans or tas[0][0] == sans[0][0]):       # tous ceux de cette note, d'un coup
                sans.append(heapq.heappop(tas))
            if tard is not None and sans:
                if any(x[2] not in juges for x in sans):        # avec les suivants, d'un coup
                    l = sorted({x[2] for x in sans + heapq.nsmallest(2 * k, tas) if x[1] < 0} - juges.keys())
                    ok = np.asarray(tard(np.array(l, np.int64))).tolist()
                    juges.update(zip(l, ok))
                    self.prevenir([x for x, o in zip(l, ok) if o])
                sans = [x for x in sans if juges[x[2]]]
            for (s, _, l, p), w in zip(sans, self.numero[np.array([x[2] for x in sans], np.int64)].tolist() if sans else ()):
                heapq.heappush(tas, (s, w, l, p))
            lot = []
            while tas and tas[0][1] >= 0 and len(lot) < k:
                lot.append(heapq.heappop(tas))
            fi = self.fiches.lire(np.array([x[2] for x in lot if x[3] is None], np.int64))
            for s, n, l, p in lot:
                if p is None:
                    w = self.decouper(fi[l]['titre'])
                    p = sum(x for x, _, formes in T.values() if formes & w)
                    s = -p * float(self.facteur(self.nombre[l]))
                if p:
                    heapq.heappush(tas, (s, n, l, p))
            while tas and tas[0][3] is not None and len(sortie) < k:
                sortie.append(heapq.heappop(tas))
        return sortie + tas


def case_mot(mot):
    b = np.frombuffer(mot.encode('utf-8', 'ignore'), np.uint8)
    return int(mots_titres(b, np.array([len(b)], np.int64))[1][0])


# ---------------------------------------------------------------- manifeste : version, fichiers, morceaux et empreintes
VERSION_FORMAT = 2          # 2 = 1 + parties facultatives déclarées dans « parties » (richesse, graphe version 2)
VERSIONS_LUES = (1, 2)
F_MANIFESTE = os.path.join(DOSSIER, 'manifeste.json')


def octets_graphe(debut_blocs, largeur, p):
    """Octet de début, dans graphe.bin, du point rangé p (p = n : fin du fichier)."""
    b = p // BLOC_GRAPHE
    w = np.asarray(largeur[b * BLOC_GRAPHE:p]).astype(np.int64)
    return int(debut_blocs[b] + ((K * w + 7) // 8).sum())


def etape_manifeste(torch, etat, red, mm, a):
    """manifeste.json : version du format, paramètres, chaque fichier (type, forme, taille) et les MORCEAUX : un par
    super-groupe (groupes [g0, g1), positions [p0, p1), octets de graphe.bin [o0, o1)), avec l'empreinte BLAKE2b-128
    des octets du morceau dans chaque fichier rangé. Un morceau se lit, se vérifie et se sert seul."""
    import hashlib
    exiger(etat, 'manifeste', 'kmeans', 'ranger', 'graphe')
    t0 = time.time()
    debut = ouvrir('groupe_debut')[:]
    sd = ouvrir('super_debut')[:]
    blocs = ouvrir('graphe_blocs')[:]
    larg = ouvrir('graphe_largeur')
    rich = etat_richesse(etat).get('fini')
    tit, mots = etat_titres(etat), etat_mots(etat)
    g2 = etat['etapes'].get('graphe2', {}).get('fini')
    rangees = {x: ouvrir(x) for x in ['tri_' + c for c in TRI] + ['ordre', 'graphe_largeur'] + (['tri_richesse'] if rich else [])
               + (['graphe2_largeur'] if g2 else [])}
    par_groupe = {x: ouvrir(x) for x in ('groupe_centre', 'groupe_nq', 'groupe_cat', 'groupe_cat_q', 'groupe_an', 'groupe_d',
                                         'groupe_theme', 'groupe_theme_part', 'groupe_reps', 'groupe_voisins', 'groupe_sims', 'groupe_liens')
                  + (('groupe_voisins2',) if g2 else ())}
    blocs2 = ouvrir('graphe2_blocs')[:] if g2 else None
    larg2 = ouvrir('graphe2_largeur') if g2 else None
    gb2 = np.memmap(fichier('graphe2', '.bin'), dtype=np.uint8, mode='r') if g2 else None
    gb = np.memmap(fichier('graphe', '.bin'), dtype=np.uint8, mode='r')
    entiers = {}                                                # petits fichiers : une empreinte du fichier entier
    for nom in ('groupe_debut', 'super_debut', 'super_centre', 'graphe_blocs', 'graphe2_blocs', 'fiches_blocs',
                'fiches_fichier_bloc', 'richesse_comptes'):
        if os.path.exists(fichier(nom)) and (g2 or nom != 'graphe2_blocs') and (rich or nom != 'richesse_comptes'):
            entiers[nom + '.npy'] = empreinte_fichier(fichier(nom))
    par_ligne = ['rang'] + (['richesse_lignes'] if rich else [])  # rangés par ligne d'origine : tranches égales par morceau
    S, n = len(sd) - 1, etat['n']
    morceaux = []
    for s in range(len(sd) - 1):
        g0, g1 = int(sd[s]), int(sd[s + 1])
        p0, p1 = int(debut[g0]), int(debut[g1])
        o0, o1 = octets_graphe(blocs, larg, p0), octets_graphe(blocs, larg, p1)
        h = hashlib.blake2b(digest_size=16)
        for nom, x in rangees.items():
            h.update(np.ascontiguousarray(x[p0:p1]).tobytes())
        for nom, x in par_groupe.items():
            h.update(np.ascontiguousarray(x[g0:g1]).tobytes())
        h.update(np.asarray(gb[o0:o1]).tobytes())
        m = {'super': s, 'groupes': [g0, g1], 'positions': [p0, p1], 'graphe_octets': [o0, o1]}
        if g2:
            q0, q1 = octets_graphe(blocs2, larg2, p0), octets_graphe(blocs2, larg2, p1)
            h.update(np.asarray(gb2[q0:q1]).tobytes())
            m['graphe2_octets'] = [q0, q1]
        m['empreinte'] = h.hexdigest()
        l0, l1 = s * n // S, (s + 1) * n // S
        hl = hashlib.blake2b(digest_size=16)
        for nom in par_ligne:
            hl.update(np.ascontiguousarray(ouvrir(nom)[l0:l1]).tobytes())
        m['lignes'], m['empreinte_lignes'] = [l0, l1], hl.hexdigest()
        morceaux.append(m)
    fichiers = {}
    for f in sorted(os.listdir(DOSSIER)):
        if not g2 and (f.startswith('graphe2') or f == 'groupe_voisins2.npy'):       # en cours : pas encore du format
            continue
        if f.startswith('_') or '.tmp' in f or f in MOTS and not mots.get('fini'):   # temporaires, étape en cours
            continue
        if f.endswith('.npy'):
            x = ouvrir(f[:-4])
            fichiers[f] = {'type': x.dtype.str, 'forme': list(x.shape), 'octets': os.path.getsize(os.path.join(DOSSIER, f))}
        elif f.endswith('.bin'):
            fichiers[f] = {'type': '|u1', 'octets': os.path.getsize(os.path.join(DOSSIER, f))}
    man = {'format': 'cosmos-liens', 'version': VERSION_FORMAT, 'signature_codes': etat['signature'], 'n': etat['n'], 'D': etat['D'],
           'groupes': etat['C'], 'K': etat['K'], 'sondes': etat['sondes'], 'bloc_graphe': BLOC_GRAPHE, 'lignes_bloc_fiches': LIGNES_BLOC_FICHES,
           'seuil_qualite_octet': etat['seuil_qualite'], 'ordre_octets': 'petit-boutiste (sauf graphe.bin : bits de poids fort d\'abord)',
           'empreinte': 'blake2b-128 des octets du morceau, fichiers rangés puis par groupe puis graphe.bin, dans l\'ordre de la liste',
           'fichiers_ranges': list(rangees), 'fichiers_par_groupe': list(par_groupe), 'fichiers': fichiers, 'morceaux': morceaux,
           'fichiers_par_ligne': par_ligne, 'empreinte_lignes': 'blake2b-128 de la tranche [l0, l1) de chaque fichier par ligne',
           'empreintes_fichiers_entiers': entiers,
           'parties': {
               'richesse': None if not rich else {
                   'fichiers': ['tri_richesse.npy', 'richesse_lignes.npy', 'richesse_comptes.npy'],
                   'definition': 'octet = min(255, arrondi(2 × bits)) ; bits = somme sur les mots du titre de log2(N / compte(mot)), '
                                 'sans les %d mots les plus fréquents, les mots d\'une lettre et les nombres (liens.etape_richesse)' % MOTS_VIDES,
                   'seuil_defaut_bits': M.RICHESSE_PISTE, 'actif_par_defaut': list(M.RICHESSE_ACTIVE),
                   'seuil_defaut_defini_dans': 'cosmos/moteur.py RICHESSE_PISTE'},
               'titres': None if not tit.get('fini') else {
                   'fichiers': [x + '.npy' for x in TITRES], 'bits_seaux': tit['bits_seaux'], 'entrees': tit['entrees'],
                   'definition': 'clé = empreinte du titre normalisé (liens.titre_normal, liens.cles_textes) ; seau = ses bits_seaux bits du '
                                 'haut, empreinte = les 16 suivants ; à clé égale, les plus citées d\'abord',
                   'empreintes': tit['empreintes']},
               'mots': None if not mots.get('fini') else {
                   'fichiers': list(MOTS), 'cases': CASES_MOTS, 'bloc': BLOC_MOTS, 'paires': mots['paires'],
                   'definition': 'index inversé : case du mot (liens.mots_index) -> lignes de oa croissantes, en écarts de 1 à 5 octets de 7 bits '
                                 '(poids faibles d\'abord, bit du haut au dernier) ; sans les %d mots les plus fréquents' % MOTS_VIDES,
                   'empreintes': mots['empreintes']},
               'graphe2': None if not g2 else {
                   'fichiers': ['graphe2.bin', 'graphe2_largeur.npy', 'graphe2_blocs.npy', 'groupe_voisins2.npy'],
                   'liste': etat['etapes']['graphe2'].get('liste'), 'choix': etat['etapes']['graphe2'].get('choix'),
                   'verifie': etat['etapes']['graphe2'].get('rappel') is not None,
                   'rappel': etat['etapes']['graphe2'].get('rappel'),
                   'codage': 'comme graphe.bin, indices dans la concaténation des groupes de groupe_voisins2[groupe du point]'}},
           'ecrit_le': time.strftime('%Y-%m-%d %H:%M:%S')}
    M.ecrire_json(F_MANIFESTE, man)
    dire('manifeste : version %d, %d fichiers, %d morceaux (un par super-groupe) avec empreintes, en %.0f s'
         % (VERSION_FORMAT, len(fichiers), len(morceaux), time.time() - t0))


def verifier_morceau(s):
    """Recalcule l'empreinte du morceau s et la compare au manifeste (vrai / faux)."""
    import hashlib
    man = json.load(open(F_MANIFESTE, encoding='utf-8'))
    m = man['morceaux'][s]
    (g0, g1), (p0, p1), (o0, o1) = m['groupes'], m['positions'], m['graphe_octets']
    h = hashlib.blake2b(digest_size=16)
    for nom in man['fichiers_ranges']:
        h.update(np.ascontiguousarray(ouvrir(nom)[p0:p1]).tobytes())
    for nom in man['fichiers_par_groupe']:
        h.update(np.ascontiguousarray(ouvrir(nom)[g0:g1]).tobytes())
    h.update(np.asarray(np.memmap(fichier('graphe', '.bin'), dtype=np.uint8, mode='r')[o0:o1]).tobytes())
    if 'graphe2_octets' in m:
        q0, q1 = m['graphe2_octets']
        h.update(np.asarray(np.memmap(fichier('graphe2', '.bin'), dtype=np.uint8, mode='r')[q0:q1]).tobytes())
    if h.hexdigest() != m['empreinte']:
        return False
    if 'empreinte_lignes' in m:                                 # (manifestes d'avant le 21/12/2026 : sans ces deux contrôles)
        l0, l1 = m['lignes']
        hl = hashlib.blake2b(digest_size=16)
        for nom in man.get('fichiers_par_ligne', []):
            hl.update(np.ascontiguousarray(ouvrir(nom)[l0:l1]).tobytes())
        if hl.hexdigest() != m['empreinte_lignes']:
            return False
    return all(os.path.exists(os.path.join(DOSSIER, f)) and empreinte_fichier(os.path.join(DOSSIER, f)) == e
               for f, e in man.get('empreintes_fichiers_entiers', {}).items())


def empreinte_fichier(chemin):
    import hashlib
    h = hashlib.blake2b(digest_size=16)
    with open(chemin, 'rb') as f:
        for bloc in iter(lambda: f.read(1 << 22), b''):
            h.update(bloc)
    return h.hexdigest()


@partie(('mesures', 'latence'))
def etape_latence(torch, etat, red, mm, a):
    """Latence des requêtes, service lancé (port --port) : une requête à la fois, puis 32 envoyées ensemble."""
    import concurrent.futures
    port = a.port or M.PORT
    if not M.service_ouvert(port):
        sys.exit('latence : pas de service sur le port %d' % port)
    n = etat['n']
    rng = np.random.default_rng(9)
    lignes = np.sort(rng.choice(n, 64, replace=False))
    ids = ['W%d' % int(x) for x in np.load(os.path.join(M.MOTEUR, 'oa', 'id.npy'), mmap_mode='r')[lignes]]
    textes = ['early warning signals before a critical transition', 'price spikes when a supply suddenly drops',
              'optimal stopping under uncertainty', 'synchronization of coupled oscillators', 'inventory control with random demand',
              'percolation threshold in random networks', 'foraging decisions of animals under risk', 'cascade failures in power grids']
    graine = int(time.time())                                  # textes jamais lus : le service garde les vecteurs déjà lus
    textes = ['%s (%d)' % (x, graine) for x in textes]
    T = lambda i: '%s %d' % (textes[i % 8], i)                  # noqa: E731
    demandes = {
        'voisins': lambda i: {'commande': 'voisins', 'id': ids[i % 64], 'k': 10},
        'chercher (texte)': lambda i: {'commande': 'chercher', 'textes': [T(i)], 'k': 20},
        'chercher (texte déjà lu)': lambda i: {'commande': 'chercher', 'textes': [T(0)], 'k': 20},
        'chercher par constellation, qualité': lambda i: {'commande': 'chercher', 'textes': [T(i + 100)], 'k': 10, 'par': 'cat',
                                                           'cites_min': M.CITES_PISTE, 'd_min': 0.5},
        'chemin': lambda i: {'commande': 'chemin', 'depart': ids[i % 64], 'arrivee': 'centre'},
        'mesurer': lambda i: {'commande': 'mesurer', 'ids': [ids[i % 64]]},
        'groupe': lambda i: {'commande': 'groupe', 'id': 'G%d' % (i * 977 % etat['C'])},
        'centre (texte)': lambda i: {'commande': 'centre', 'centre': T(i + 200)},
        'ponts': lambda i: {'commande': 'ponts', 'textes': ['forecast electricity price spikes when wind power output drops suddenly'],
                            'mecanismes': [T(i + 300)], 'k': 5, 'chaines': 2},
    }
    res = etat.setdefault('mesures', {}).setdefault('latence', {})
    for nom, fabrique in demandes.items():
        M.demander(fabrique(99), port)                                   # chauffe
        un = []
        for i in range(8):
            t0 = time.time()
            r = M.demander(fabrique(i), port)
            un.append(time.time() - t0)
            if r is None or 'erreur' in r:
                dire('latence : %s : erreur %s' % (nom, r and r.get('erreur')))
                break
        t0 = time.time()
        with concurrent.futures.ThreadPoolExecutor(32) as ex:
            list(ex.map(lambda i: M.demander(fabrique(i), port), range(32)))
        lot = time.time() - t0
        res[nom] = {'une_requete_s_mediane': round(float(np.median(un)), 4), 'une_requete_s_max': round(float(np.max(un)), 4),
                    '32_ensemble_s': round(lot, 3)}
        dire('latence : %-40s une requête : médiane %.3f s (max %.3f) ; 32 envoyées ensemble : %.2f s au total'
             % (nom, np.median(un), np.max(un), lot))
    r = M.demander({'commande': 'etat'}, port)
    if r and 'memoire' in r:
        res['memoire_service'] = r['memoire']
        dire('latence : mémoire du service %s' % json.dumps(r['memoire']))
    ecrire_etat(etat)


def signature_couche(nom):
    f = os.path.join(M.MOTEUR, nom, 'index.json')
    ix = json.load(open(f, encoding='utf-8')) if os.path.exists(f) else {}
    return {'signature_couche': ix.get('signature'), 'n_couche': ix.get('n')}


def couche_accordee(nom, etat):
    """Voisins précalculés d'une couche : servis seulement s'ils ont été faits pour ces codes oa et ces codes de la
    couche (nom_couche.json, écrit par l'étape couches). Fichiers d'avant le 21/12/2026, sans cette note : servis."""
    f = fichier(nom + '_couche', '.json')
    if not os.path.exists(f):
        return not d_avant(fichier(nom + '_voisins'), 'oa', nom)
    note_ = json.load(open(f, encoding='utf-8'))
    return note_.get('signature_oa') == etat['signature'] and \
        {k: note_.get(k) for k in ('signature_couche', 'n_couche')} == signature_couche(nom)


def etape_couches(torch, etat, red, mm, a):
    """Sujets et moissons : leurs K plus proches publications (par l'index) et leur groupe. Refait à chaque appel
    (quelques minutes au plus) ; « --couche moissons » quand les moissons seront codées."""
    mo = M.Moteur(service=False)
    if mo.index is None:
        sys.exit('couches : index pas prêt (%s)' % mo.index_raison)
    for nom in (a.couche.split(',') if a.couche else ['sujets', 'moissons']):
        if nom not in mo.couches:
            dire('couches : %s pas codée, passée' % nom)
            continue
        c = mo.couches[nom]
        t0 = time.time()
        V = np.zeros((c.n, K), np.uint32)
        G = np.zeros(c.n, np.uint32)
        for a0 in range(0, c.n, 4096):                          # groupe de chaque point
            Z = red.decoder(torch, torch.from_numpy(np.asarray(c.mm['code'][a0:a0 + 4096])).to(mo.dev))
            G[a0:a0 + 4096] = (torch.nn.functional.normalize(Z.float(), dim=-1) @ mo.index.cg.T).argmax(1).cpu().numpy()
        ordre = np.argsort(G, kind='stable')                    # lots de points voisins : les groupes lus se recouvrent
        for a0 in range(0, c.n, 128):
            sel = np.sort(ordre[a0:a0 + 128])
            Z = red.decoder(torch, torch.from_numpy(np.asarray(c.mm['code'][sel])).to(mo.dev))
            listes = mo.chercher_codes(Z, ['oa'], K, False, {})
            for i, liste in zip(sel, listes):
                lignes = [x[2] for x in liste[0]][:K]
                V[i, :len(lignes)] = lignes
                V[i, len(lignes):] = lignes[-1] if lignes else 0
        sauver(nom + '_voisins', V)
        sauver(nom + '_groupe', G)
        M.ecrire_json(fichier(nom + '_couche', '.json'), {'signature_oa': etat['signature'], **signature_couche(nom)})
        dire('couches : %s, %d points reliés à leurs %d plus proches publications en %.0f s' % (nom, c.n, K, time.time() - t0))


@partie(lambda e: [('mesures', c) for c in e.get('mesures', {}) if c != 'latence'])
def etape_mesures(torch, etat, red, mm, a):
    """Rappel du graphe et de l'index par rapport au balayage complet ; lecture du graphe ; écrit dans liens.log."""
    exiger(etat, 'mesures', 'ranger', 'graphe')
    mo = M.Moteur(service=True, budget_go=a.budget_go if hasattr(a, 'budget_go') else None)
    ix = mo.index
    n = etat['n']
    rng = np.random.default_rng(3)
    oa = mo.couches['oa']
    e = torch.from_numpy(red.echelle).cuda()
    res = etat.setdefault('mesures', {})
    # 1. graphe : K voisins du graphe contre les K exacts (balayage complet des codes), 2 000 points tirés au hasard
    if ix.graphe is not None:
        nb = 2000
        P = np.sort(rng.choice(n, nb, replace=False))
        Zq = torch.nn.functional.normalize(torch.from_numpy(np.asarray(ix.tri['code'][P])).cuda().float() * e, dim=-1).half()
        meil_v = torch.full((nb, K + 1), -2.0, device='cuda')
        meil_i = torch.full((nb, K + 1), -1, dtype=torch.long, device='cuda')
        t0 = time.time()
        B = 1 << 22
        for a0 in range(0, n, B):
            Zb = torch.nn.functional.normalize(torch.from_numpy(np.asarray(ix.tri['code'][a0:a0 + B])).cuda().float() * e, dim=-1).half()
            for b0 in range(0, Zb.shape[0], 1 << 16):
                v, i = (Zq @ Zb[b0:b0 + (1 << 16)].T).topk(K + 1, dim=1)
                v, i = torch.cat([meil_v, v.float()], 1), torch.cat([meil_i, i + a0 + b0], 1)
                t = v.topk(K + 1, dim=1)
                meil_v, meil_i = t.values, i.gather(1, t.indices)
        exact_i = meil_i.cpu().numpy()
        exact_v = meil_v.cpu().numpy()
        t_exact = time.time() - t0
        Vg = ix.graphe.voisins(P)
        rap, rap1, ok_s = [], [], []
        Zg = torch.nn.functional.normalize(torch.from_numpy(np.asarray(ix.tri['code'][Vg.ravel()])).cuda().float() * e, dim=-1).half()
        sg = (Zg.view(nb, K, -1).float() * Zq[:, None, :].float()).sum(-1).cpu().numpy()
        for j in range(nb):
            ex = [x for x in exact_i[j] if x != P[j]][:K]
            exv = [v for x, v in zip(exact_i[j], exact_v[j]) if x != P[j]][:K]
            rap.append(len(set(ex) & set(Vg[j].tolist())) / K)
            rap1.append(ex[0] in set(Vg[j].tolist()))
            ok_s.append(float(np.mean(sg[j] >= exv[-1] - 1e-3)))
        res['graphe'] = {'points': nb, 'rappel_K': round(float(np.mean(rap)), 4), 'rappel_1': round(float(np.mean(rap1)), 4),
                         'part_au_moins_aussi_proches_que_le_K_e_exact': round(float(np.mean(ok_s)), 4),
                         'balayage_exact_s': round(t_exact, 1)}
        dire('mesures : graphe, %d points : rappel des %d plus proches %.4f, du plus proche %.4f ; part des voisins du graphe au moins '
             'aussi proches que le %de exact %.4f (balayage exact %.0f s)' % (nb, K, res['graphe']['rappel_K'], res['graphe']['rappel_1'], K,
                                                                               res['graphe']['part_au_moins_aussi_proches_que_le_K_e_exact'], t_exact))
        # lecture : voisins d'un point, parcours de 1 000 points (en largeur), format compact en RAM
        g = ix.graphe
        t0 = time.time()
        for p in P[:200]:
            g.voisins(np.array([p]))
        t_un = (time.time() - t0) / 200
        t0 = time.time()
        vus, front = {int(P[0])}, [int(P[0])]
        vus = np.array([P[0]], dtype=np.int64)
        front = vus
        while len(vus) < 1000 and len(front):
            front = np.setdiff1d(np.unique(g.voisins(front)), vus)
            vus = np.union1d(vus, front)
        t_parc = time.time() - t0
        naif = np.zeros((min(n, 1 << 22), K), np.uint32)            # format naïf en RAM, pour comparer
        t0 = time.time()
        for p in P[:200]:
            naif[p % len(naif)]
        t_naif = (time.time() - t0) / 200
        res['lecture_graphe'] = {'octets_par_lien': round((os.path.getsize(fichier('graphe', '.bin')) + n + g.blocs.nbytes) / (n * K), 3),
                                 'go': round(g.octets / 1e9, 3), 'go_format_naif': round(n * K * 5 / 1e9, 3),
                                 'voisins_d_un_point_ms': round(1e3 * t_un, 3), 'parcours_1000_points_ms': round(1e3 * t_parc, 1),
                                 'points_parcourus': len(vus), 'format_naif_un_point_ms': round(1e3 * t_naif, 4)}
        dire('mesures : graphe compact %.3f octets par lien (%.2f Go, format naïf %.2f Go) ; voisins d\'un point %.3f ms '
             '(format naïf en RAM %.4f ms) ; parcours en largeur de %d points %.1f ms'
             % (res['lecture_graphe']['octets_par_lien'], g.octets / 1e9, n * K * 5 / 1e9, 1e3 * t_un, 1e3 * t_naif, len(vus), 1e3 * t_parc))
    # 2. index : chercher (k = 20) et recherche « ponts » (par constellation, d ≥ 0,5, citations ≥ 5, k = 10) contre --exact
    req = []
    if 'sujets' in mo.couches:
        s = mo.couches['sujets']
        L = np.sort(rng.choice(s.n, min(32, s.n), replace=False))
        req.append(np.asarray(s.mm['code'][L]))
    req.append(np.asarray(oa.mm['code'][np.sort(rng.choice(n, 32, replace=False))]))
    Z = red.decoder(torch, torch.from_numpy(np.concatenate(req)).cuda())
    for nom_m, k, par, f in (('chercher', 20, False, {}), ('ponts', 10, True, {'d_min': 0.5, 'cites_min': M.CITES_PISTE})):
        r = {}
        voies = []
        for mode in ('exact', 'index', 'seule'):                # seule : une requête à la fois (usage d'un agent)
            g = dict(f, exact=(mode == 'exact'))
            t0 = time.time()
            out = []
            pas = 1 if mode == 'seule' else 32
            for a0 in range(0, len(Z), pas):
                out += mo.chercher_codes(Z[a0:a0 + pas], ['oa'], k, par, g)
                if mode != 'exact':
                    voies.append(mo._sondes[0] if isinstance(mo._sondes[0], str) else 'index')
            r[mode] = (out, time.time() - t0)

        def rappel(cle):
            rap = []
            for ex, ap in zip(r['exact'][0], r[cle][0]):
                for le, la in zip(ex, ap):
                    if le:
                        rap.append(len({x[2] for x in le} & {x[2] for x in la}) / len(le))
            return rap
        rap = rappel('index')
        res['index_' + nom_m] = {'requetes': len(Z), 'k': k, 'rappel': round(float(np.mean(rap)), 4),
                                 'exact_s_par_lot_de_32': round(r['exact'][1] / -(-len(Z) // 32), 3),
                                 'index_s_par_lot_de_32': round(r['index'][1] / -(-len(Z) // 32), 3),
                                 'points_sondes': POINTS_SONDES, 'facteur_k': FACTEUR_K,
                                 'rappel_seule': round(float(np.mean(rappel('seule'))), 4),
                                 'seule_s_moyenne': round(r['seule'][1] / len(Z), 3), 'voies': {v: voies.count(v) for v in set(voies)}}
        dire('mesures : index, %s (k = %d%s) : rappel %.4f sur %d requêtes ; %.3f s par lot de 32 contre %.3f s en balayage complet'
             % (nom_m, k, ', par constellation, d ≥ 0,5, citations ≥ %d' % M.CITES_PISTE if par else '', res['index_' + nom_m]['rappel'],
                len(Z), res['index_' + nom_m]['index_s_par_lot_de_32'], res['index_' + nom_m]['exact_s_par_lot_de_32']))
        dire('mesures : index, %s, une requête à la fois : rappel %.4f ; %.3f s par requête en moyenne ; voies choisies %s'
             % (nom_m, res['index_' + nom_m]['rappel_seule'], r['seule'][1] / len(Z), res['index_' + nom_m]['voies']))
    _, _, rho, err = ix.etalon()
    res['etalon_d'] = {'correlation_rangs': round(rho, 4), 'ecart_moyen': round(err, 4)}
    ecrire_etat(etat)

# -*- coding: utf-8 -*-
"""La carte : une seule méthode de position pour toutes les couches du cosmos.

MÉTHODE
  1. Chaque élément devient un VECTEUR DE SENS (1024 nombres) :
       - sujets rédigés, moissons, thèmes : lus directement par le grand modèle de langue ;
       - publications OpenAlex (des centaines de millions) : lues par l'élève (eleve.py), qui imite le grand modèle.
  2. On retire de chaque vecteur le « sens moyen » d'une publication (ce que tous les textes ont en commun) :
     ce qui reste est ce qui distingue l'élément. Sans cela tout semble à la même distance du centre.
  3. DISTANCE au centre = 1 - ressemblance avec le vecteur du centre (les phrases de reglages.json),
     ramenée entre 0 (le plus proche) et 1 (les confins) avec les mêmes bornes pour toutes les couches.
  4. DIRECTION = place sur une sphère où deux éléments de sens voisin sont voisins. Calculée sur ce qui reste
     du vecteur une fois ôtée la part « centre » (la direction dit de quel lointain il s'agit) :
       - 174 019 ANCRES bien réparties (tous les sujets rédigés, tous les thèmes, des publications de chaque thème,
         des moissons) sont étalées sur la sphère par UMAP ;
       - une « boussole » (petit réseau) apprend sur les ancres à rendre la direction d'un vecteur quelconque,
         puis place tout le reste. Sa justesse est mesurée sur des ancres mises de côté.
  5. CONSTELLATION (couleur) = celle du thème principal de l'élément ; à défaut, celle du thème le plus ressemblant.

ÉTAPES (dans l'ordre ; chacune écrit dans brut/_cosmos et peut être relancée)
  ancres     fabrique la carte (carte.pt) et rend compte de sa justesse
  sujets     place les sujets rédigés                -> places/sujets.parquet
  oeuvres    place les publications OpenAlex gardées -> places/oa_NNNN.parquet (reprend là où il s'était arrêté)
             lit brut/openalex/works et frais.parquet, en ne gardant que les id de gardes.parquet ;
             plusieurs processus préparent les textes, un seul calcule sur la carte graphique
  moissons   lit puis place les moissons             -> places/moissons.parquet
             un texte déjà lu ne l'est jamais deux fois, même si moissons.parquet a changé ; la lecture se fait dans un
             programme à part, qui rend toute la carte graphique tant que l'utilisateur joue (DRAPEAU_JEU) et reprend seul ;
             arrêt propre s'il reste moins de 50 Go libres (DISQUE_MIN). Ne pas lancer « dedoublonner.py moissons » pendant ce temps
  adopter ANCIEN.parquet
             rend utilisables les vecteurs lus avant le 23/12/2026 (tranche_*.npy, sans empreintes) : ANCIEN est la copie du
             moissons.parquet qui a servi à les lire, faite en gardant sa date (cp -p). 1 000 textes sont relus d'abord ; un seul écart et rien n'est adopté

Usage, depuis la racine du dépôt :  cosmos\\_venv\\Scripts\\python.exe cosmos\\carte.py <étape>
"""
import glob
import hashlib
import json
import math
import os
import shutil
import sys
import time

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from outils import (CACHE, LONGUEUR_MOISSON, RACINE, REGLAGES, Modele, base, cellules, empreintes_moissons, en_pause, fichier_de_pause, lire_sujets,  # noqa: E402
                    lire_themes, note, perime, texte_moisson, texte_sujet, vecteurs_lus)

os.chdir(RACINE)
F_CARTE = os.path.join(CACHE, 'carte.pt')
PLACES = os.path.join(CACHE, 'places')
GARDES = os.path.join(CACHE, 'gardes.parquet')            # liste des publications gardées (dedoublonner.py)
FRAIS = os.path.join(CACHE, 'frais.parquet')              # fiches récentes absentes de l'instantané
MOISSONS = os.path.join(CACHE, 'moissons.parquet').replace('\\', '/')
CLES = [c['cle'] for c in REGLAGES['constellations']]
TYPES_OA = ['article', 'dataset', 'other', 'book-chapter', 'dissertation', 'conference-paper', 'book', 'paratext', 'preprint',
            'conference-abstract', 'report', 'reference-entry', 'book-review', 'libguides', 'peer-review', 'editorial', 'review',
            'erratum', 'letter', 'supplementary-materials', 'standard', 'software', 'retraction', 'data-paper', 'software-paper']


# ---------------------------------------------------------------- vecteurs lus par le grand modèle (gardés sur disque)
def vecteurs_sujets(sujets, modele=None):
    f_vec, f_idx = os.path.join(CACHE, 'vecteurs.npy'), os.path.join(CACHE, 'vecteurs.json')
    textes = [texte_sujet(s) for s in sujets]
    empreintes = [hashlib.md5(x.encode('utf-8')).hexdigest() for x in textes]
    connus = {}
    if os.path.exists(f_vec) and os.path.exists(f_idx):
        idx = json.load(open(f_idx, encoding='utf-8'))
        if idx.get('modele') == REGLAGES['modele']:
            anciens = np.load(f_vec)
            connus = {h: anciens[i] for i, h in enumerate(idx['empreintes'])}
    manquants = [i for i, h in enumerate(empreintes) if h not in connus]
    E = np.zeros((len(sujets), 1024), dtype=np.float16)
    for i, h in enumerate(empreintes):
        if h in connus:
            E[i] = connus[h]
    if manquants:
        note(len(manquants), 'sujets à lire')
        E[manquants] = (modele or Modele()).plonger([textes[i] for i in manquants], lot=96)
        if os.path.exists(f_idx):                              # l'index d'abord : une coupure entre les deux écritures ne doit
            os.remove(f_idx)                                   # jamais laisser d'anciennes empreintes devant de nouveaux vecteurs
        os.makedirs(CACHE, exist_ok=True)
        np.save(f_vec, E)
        json.dump({'modele': REGLAGES['modele'], 'empreintes': empreintes}, open(f_idx + '.tmp', 'w', encoding='utf-8'))
        os.replace(f_idx + '.tmp', f_idx)
    return E


def axe_vertical_vide(D):
    """Tourne la sphère pour que ses deux pôles tombent dans la zone la moins peuplée :
    l'aplatissement en disque (fait à l'affichage) dérange alors le moins d'éléments possible."""
    gen = np.random.default_rng(7)
    axes = gen.normal(size=(4000, 3)).astype(np.float32)
    axes /= np.linalg.norm(axes, axis=1, keepdims=True)
    pres = np.zeros(len(axes), dtype=np.int64)
    for a in range(0, len(D), 20000):
        pres += (np.abs(D[a:a + 20000] @ axes.T) > math.cos(math.radians(28))).sum(axis=0)
    axe = axes[int(np.argmin(pres))]
    note('pôles : %d ancres à moins de 28° (au hasard : %d)' % (pres.min(), int(np.median(pres))))
    aide = np.array([1.0, 0.0, 0.0], dtype=np.float32) if abs(axe[0]) < 0.9 else np.array([0.0, 0.0, 1.0], dtype=np.float32)
    u = np.cross(axe, aide)
    u /= np.linalg.norm(u)
    w = np.cross(axe, u)
    return np.stack([D @ u, D @ axe, D @ w], axis=1).astype(np.float32)


def fabriquer_boussole(torch):
    nn = torch.nn
    return nn.Sequential(nn.Linear(64, 1024), nn.GELU(), nn.Linear(1024, 1024), nn.GELU(), nn.Linear(1024, 1024), nn.GELU(), nn.Linear(1024, 3))


def entrainer_boussole(torch, Z, D, tours=160):
    b = fabriquer_boussole(torch).cuda()
    opt = torch.optim.AdamW(b.parameters(), lr=1e-3, weight_decay=1e-4)
    pas_total, pas, lot = tours * (len(Z) // 2048 + 1), 0, 2048
    for _ in range(tours):
        ordre = torch.randperm(len(Z), device='cuda')
        for a in range(0, len(Z), lot):
            idx = ordre[a:a + lot]
            opt.param_groups[0]['lr'] = 1e-3 * 0.5 * (1 + math.cos(math.pi * pas / pas_total)) + 1e-6
            perte = (1 - torch.nn.functional.cosine_similarity(b(Z[idx]), D[idx], dim=-1)).mean()
            opt.zero_grad(); perte.backward(); opt.step()
            pas += 1
    return b.eval()


def ecart_degres(torch, A, B):
    return torch.rad2deg(torch.acos((torch.nn.functional.normalize(A, dim=-1) * B).sum(-1).clamp(-1, 1)))


# ---------------------------------------------------------------- étape « ancres »
def ancres():
    import torch
    import umap
    from eleve import F_CIBLES, Lecteur, indices_themes, lire_exemples
    con = base()
    lecteur = Lecteur()
    mu, c = lecteur.mu, lecteur.centre
    liste_t = lecteur.themes
    themes = lire_themes()
    modele = Modele()
    sujets = lire_sujets()
    Es = vecteurs_sujets(sujets, modele)
    Et = modele.plonger([themes[t]['texte'] for t in liste_t], lot=64, longueur=256)
    lm = con.sql(f"SELECT titre, resume FROM read_parquet('{MOISSONS}') WHERE hash(titre) % 55 = 3").fetchall()
    Em = modele.plonger([texte_moisson(*l) for l in lm], lot=96, longueur=192)
    del modele
    torch.cuda.empty_cache()

    ex = list(zip(*lire_exemples()))                            # (texte, thèmes), dans l'ordre des vecteurs
    Eo = np.load(F_CIBLES, mmap_mode='r')
    assert len(ex) == len(Eo), 'exemples et vecteurs ne correspondent pas : relancer eleve.py exemples'
    # publications-ancres : au plus 20 par thème principal, pour couvrir toute la carte et pas seulement la médecine
    compte, choisies = {}, []
    for k in range(20000, len(ex)):                            # les 20 000 premières servent de contrôle (jamais vues par l'élève)
        t = (ex[k][1] or [None])[0]
        if compte.get(t, 0) < (6000 if t is None else 20):
            compte[t] = compte.get(t, 0) + 1
            choisies.append(k)
    choisies = np.array(choisies)
    note('ancres : %d sujets, %d thèmes, %d moissons, %d publications' % (len(Es), len(Et), len(Em), len(choisies)))

    def recentrer(X):
        X = np.asarray(X, dtype=np.float32) - mu
        return X / (np.linalg.norm(X, axis=1, keepdims=True) + 1e-9)

    Xt = recentrer(Et)
    X = np.concatenate([recentrer(Es), Xt, recentrer(Em), recentrer(Eo[np.sort(choisies)])])
    genre = np.concatenate([np.full(len(Es), 0), np.full(len(Et), 1), np.full(len(Em), 2), np.full(len(choisies), 3)]).astype(np.uint8)
    s = X @ c
    Xg = torch.from_numpy(X).cuda()
    cg = torch.from_numpy(c).cuda()
    R = torch.nn.functional.normalize(Xg - (Xg @ cg)[:, None] * cg, dim=-1)
    m_r = R.mean(0, keepdim=True)
    _, _, V = torch.pca_lowrank(R - m_r, q=64, center=False, niter=4)
    Z = torch.nn.functional.normalize((R - m_r) @ V, dim=-1)

    # constellations des ancres
    champ_cat = REGLAGES['champs_openalex']
    cat_theme = np.array([255] + [CLES.index(champ_cat.get(themes[t]['champ'], 'humain')) for t in liste_t], dtype=np.uint8)
    rang = lecteur.rang
    plus_proche = (Xg @ torch.from_numpy(Xt).cuda().T).argmax(1).cpu().numpy() + 1
    cat = cat_theme[plus_proche]
    cat[:len(Es)] = [x['cat'] for x in sujets]
    cat[len(Es):len(Es) + len(Et)] = cat_theme[1:]
    debut_o = len(Es) + len(Et) + len(Em)
    for j, k in enumerate(np.sort(choisies)):
        t = (ex[k][1] or [None])[0]
        if t in rang:
            cat[debut_o + j] = cat_theme[rang[t]]

    note('UMAP sphérique sur', tuple(Z.shape))
    t0 = time.time()
    plan = umap.UMAP(n_neighbors=30, min_dist=0.35, metric='cosine', output_metric='haversine', n_components=2, n_epochs=300,
                     low_memory=True).fit(Z.cpu().numpy())
    a, b = plan.embedding_[:, 0], plan.embedding_[:, 1]
    D = np.stack([np.sin(a) * np.cos(b), np.cos(a), np.sin(a) * np.sin(b)], axis=1).astype(np.float32)
    D /= np.linalg.norm(D, axis=1, keepdims=True) + 1e-9
    D = axe_vertical_vide(D)
    e = D[cat == CLES.index('energie')].mean(0)                # orientation stable : l'énergie à l'azimut zéro
    az = math.atan2(e[2], e[0])
    D = np.stack([D[:, 0] * math.cos(az) + D[:, 2] * math.sin(az), D[:, 1], -D[:, 0] * math.sin(az) + D[:, 2] * math.cos(az)], axis=1).astype(np.float32)
    note('UMAP terminé en %.0f s' % (time.time() - t0))

    # la boussole : justesse mesurée sur 10 % d'ancres mises de côté, puis entraînement sur toutes
    Dg = torch.from_numpy(D).cuda()
    gen = torch.Generator().manual_seed(7)
    ordre = torch.randperm(len(Z), generator=gen).cuda()
    essai, appr = ordre[:len(Z) // 10], ordre[len(Z) // 10:]
    b0 = entrainer_boussole(torch, Z[appr], Dg[appr])
    with torch.no_grad():
        ecart_b = ecart_degres(torch, b0(Z[essai]), Dg[essai])
        sims = Z[essai] @ Z[appr].T                            # comparaison : moyenne des 10 ancres les plus ressemblantes
        v, i = sims.topk(10, dim=1)
        w = torch.softmax(v / 0.03, dim=1)
        ecart_v = ecart_degres(torch, (Dg[appr][i] * w[..., None]).sum(1), Dg[essai])
    note('justesse de la direction sur ancres jamais vues — boussole : médiane %.1f°, 3 sur 4 sous %.1f° ; voisins : médiane %.1f°, 3 sur 4 sous %.1f°'
         % (float(ecart_b.median()), float(ecart_b.quantile(0.75)), float(ecart_v.median()), float(ecart_v.quantile(0.75))))
    boussole = entrainer_boussole(torch, Z, Dg)

    # l'élève contre le grand modèle, sur 20 000 publications jamais vues : distance et direction
    T = indices_themes([l[1] for l in ex[:20000]], rang)
    Xe = lecteur.lire([l[0] for l in ex[:20000]], T).float()
    Xv = torch.from_numpy(recentrer(Eo[:20000])).cuda()

    def direction(Xq):
        Rq = torch.nn.functional.normalize(Xq - (Xq @ cg)[:, None] * cg, dim=-1)
        return torch.nn.functional.normalize(boussole(torch.nn.functional.normalize((Rq - m_r) @ V, dim=-1)), dim=-1)

    with torch.no_grad():
        se, sv = (Xe @ cg).cpu().numpy(), (Xv @ cg).cpu().numpy()
        pente, biais = np.polyfit(se, sv, 1)                    # l'élève est remis à l'échelle du grand modèle
        r2 = float(np.corrcoef(se, sv)[0, 1] ** 2)
        ecart_e = ecart_degres(torch, direction(Xe), direction(Xv))
    note('élève contre grand modèle — distance : accord %.2f (pente %.2f, biais %.3f) ; direction : médiane %.1f°, 3 sur 4 sous %.1f°'
         % (r2, pente, biais, float(ecart_e.median()), float(ecart_e.quantile(0.75))))

    # bornes de la distance : mêmes pour toutes les couches
    s_tout = np.concatenate([s, np.concatenate([recentrer(Eo[a:a + 100000]) @ c for a in range(0, len(Eo), 100000)])])
    bas, haut = float(np.quantile(1 - s_tout, 0.0002)), float(np.quantile(1 - s_tout, 0.9998))
    d = np.clip(((1 - s) - bas) / (haut - bas), 0, 1)
    note('distance brute : de %.3f à %.3f ; déciles de la distance (publications) : %s'
         % (bas, haut, ' '.join('%.2f' % x for x in np.quantile(np.clip(((1 - s_tout[len(s):]) - bas) / (haut - bas), 0, 1), np.arange(0.1, 1, 0.1)))))
    note('distance médiane par genre d\'ancre — ' + ', '.join('%s %.2f' % (nom, float(np.median(d[genre == j])))
                                                             for j, nom in enumerate(['sujets', 'thèmes', 'moissons', 'publications'])))
    for j, cst in enumerate(REGLAGES['constellations']):
        m = (cat == j) & (genre == 3)
        note('  %-24s distance médiane des publications-ancres %.2f' % (cst['nom'], float(np.median(d[m])) if m.any() else 0))
    proches = np.argsort(d[debut_o:])[:8]
    note('publications-ancres les plus proches du centre :', ' | '.join(ex[np.sort(choisies)[i]][0][:60] for i in proches))

    torch.save({'mu': torch.from_numpy(mu), 'centre': cg.cpu(), 'm_r': m_r.cpu(), 'V': V.cpu(), 'boussole': boussole.state_dict(),
                'pente': float(pente), 'biais': float(biais), 'bas': bas, 'haut': haut, 'themes': liste_t,
                'cat_theme': torch.from_numpy(cat_theme), 'Xt': torch.from_numpy(Xt),
                'ancres_Z': Z.half().cpu(), 'ancres_D': torch.from_numpy(D), 'ancres_cat': torch.from_numpy(cat),
                'ancres_genre': torch.from_numpy(genre), 'ancres_d': torch.from_numpy(d.astype(np.float32)),
                'mesures': {'boussole_mediane': float(ecart_b.median()), 'voisins_mediane': float(ecart_v.median()),
                            'eleve_distance_r2': r2, 'eleve_direction_mediane': float(ecart_e.median())}}, F_CARTE)
    note('écrit', F_CARTE)


# ---------------------------------------------------------------- la carte prête à l'emploi
class Carte:
    def __init__(self):
        import torch
        self.torch = torch
        k = torch.load(F_CARTE, weights_only=True, map_location='cpu')
        self.k = k
        self.c, self.m_r, self.V = k['centre'].cuda(), k['m_r'].cuda(), k['V'].cuda()
        self.mu = k['mu'].cuda()
        self.boussole = fabriquer_boussole(torch).cuda()
        self.boussole.load_state_dict(k['boussole'])
        self.boussole.eval()
        self.cat_theme, self.Xt = k['cat_theme'].cuda().long(), k['Xt'].cuda()
        self.themes = k['themes']

    def recentrer(self, E):
        """Vecteurs bruts du grand modèle (numpy) -> vecteurs recentrés de norme 1 (sur la carte graphique)."""
        X = self.torch.from_numpy(np.asarray(E, dtype=np.float32)).cuda() - self.mu
        return self.torch.nn.functional.normalize(X, dim=-1)

    def coordonnees(self, x, s):
        """Vecteurs recentrés et leur ressemblance s au centre -> les 64 nombres (norme 1) que lit la boussole."""
        F = self.torch.nn.functional
        return F.normalize((F.normalize(x - s[:, None] * self.c, dim=-1) - self.m_r) @ self.V, dim=-1)

    def placer(self, X, eleve=False, T=None):
        """X : vecteurs recentrés (n, 1024). Rend distance (n), direction (n, 3) et constellation (n), en numpy.
        eleve=True : les vecteurs viennent de l'élève, sa distance est remise à l'échelle du grand modèle."""
        torch, F = self.torch, self.torch.nn.functional
        ds, Ds, cats = [], [], []
        with torch.inference_mode():
            for a in range(0, len(X), 32768):                  # par tranches : tient dans la mémoire de la carte graphique
                x = X[a:a + 32768].float()
                s = x @ self.c
                Ds.append(F.normalize(self.boussole(self.coordonnees(x, s)), dim=-1).cpu())
                if eleve:
                    s = self.k['pente'] * s + self.k['biais']
                ds.append((((1 - s) - self.k['bas']) / (self.k['haut'] - self.k['bas'])).clamp(0, 1).cpu())
                cat = self.cat_theme[T[a:a + 32768, 0]].clone() if T is not None else torch.full((len(x),), 255, device=x.device)
                sans = cat == 255
                if sans.any():
                    cat[sans] = self.cat_theme[(x[sans] @ self.Xt.T).argmax(1) + 1]
                cats.append(cat.cpu())
        return torch.cat(ds).numpy(), torch.cat(Ds).numpy(), torch.cat(cats).numpy().astype(np.uint8)


def ecrire_places(nom, colonnes):
    import pyarrow as pa
    import pyarrow.parquet as pq
    os.makedirs(PLACES, exist_ok=True)
    chemin = os.path.join(PLACES, nom)
    pq.write_table(pa.table(colonnes), chemin + '.tmp', compression='zstd')
    os.replace(chemin + '.tmp', chemin)                        # le fichier n'apparaît que complet


def colonnes_position(d, D):
    q = np.clip(np.round(D * 32767), -32767, 32767).astype(np.int16)
    return {'x': q[:, 0], 'y': q[:, 1], 'z': q[:, 2], 'd': np.round(d * 65535).astype(np.uint16)}


def cellules_affichees(d, D):
    """Numéro de cellule calculé sur les valeurs ARRONDIES qui sont écrites : la page n'a que celles-là pour le recalculer
    (sur les valeurs exactes, 4 points sur 10 000, à moins d'un arrondi d'un bord, étaient rangés chez le voisin)."""
    p = colonnes_position(d, D)
    return cellules(np.stack([p['x'], p['y'], p['z']], axis=1) / 32767, p['d'] / 65535)


# ---------------------------------------------------------------- étape « sujets »
def placer_sujets(carte, X):
    """Les sujets qui ont servi d'ancres gardent leur place exacte, celle d'UMAP ; les autres passent par la boussole.
    Une ancre est reconnue à son vecteur, jamais à son rang : un sujet ajouté, retiré ou réécrit décale tous les rangs."""
    k, torch = carte.k, carte.torch
    d, D, _ = carte.placer(X)
    nb = int((k['ancres_genre'] == 0).sum())                    # les sujets sont les premières ancres
    reconnus = 0
    if nb:
        A = k['ancres_Z'][:nb].cuda().float()
        with torch.inference_mode():
            for a in range(0, len(X), 1024):
                x = X[a:a + 1024].float()
                v, j = (carte.coordonnees(x, x @ carte.c) @ A.T).max(1)
                ici, j = np.flatnonzero((v > 0.9995).cpu().numpy()), j.cpu().numpy()   # demi-précision : le même texte donne plus de 0,9999
                d[a + ici], D[a + ici] = k['ancres_d'][:nb].numpy()[j[ici]], k['ancres_D'][:nb].numpy()[j[ici]]
                reconnus += len(ici)
    note('%d sujets gardent leur place d\'ancre, %d placés par la boussole' % (reconnus, len(X) - reconnus))
    return d, D


def sujets():
    carte = Carte()
    liste = lire_sujets()
    E = vecteurs_sujets(liste)
    n = len(liste)
    d, D = placer_sujets(carte, carte.recentrer(E))
    col = {'rang': np.arange(n, dtype=np.int32), 'cellule': cellules_affichees(d, D), 'cat': np.array([s['cat'] for s in liste], dtype=np.uint8)}
    col.update(colonnes_position(d, D))
    ecrire_places('sujets.parquet', col)
    note('%d sujets placés ; distance médiane %.2f' % (n, float(np.median(d))))


# ---------------------------------------------------------------- étape « oeuvres »
PREPARATEURS = 6                                               # processus qui lisent les fichiers et découpent les textes en mots
F_IDS, F_NB = os.path.join(CACHE, 'gardes_ids.npy'), os.path.join(CACHE, 'gardes_n.npy')
_P = {}                                                        # état d'un processus préparateur


def _preparateur_debut(num_theme):
    os.environ['HF_HUB_OFFLINE'] = '1'                          # le découpeur est déjà sur le disque : pas d'appel au réseau
    os.environ['RAYON_NUM_THREADS'] = '2'
    from transformers import AutoTokenizer
    from eleve import MotsConnus
    _P['mots'] = MotsConnus(AutoTokenizer.from_pretrained(REGLAGES['modele']))
    _P['ids'], _P['n'] = np.load(F_IDS, mmap_mode='r'), np.load(F_NB, mmap_mode='r')   # partagés entre processus, pas recopiés
    _P['num_theme'] = num_theme


def _preparer(tache):
    """Un fichier d'origine -> (numéro, lignes lues, lots). Ne garde que les représentantes retenues par le dédoublonnage.
    Un lot = (colonnes à écrire, jetons du texte « titre | mots-clés », thèmes)."""
    import pyarrow as pa
    import pyarrow.compute as pc
    import pyarrow.parquet as pq
    k, f = tache
    ids_gardes, n_gardes, num_theme = _P['ids'], _P['n'], _P['num_theme']
    rang_type = {t: i for i, t in enumerate(TYPES_OA)}
    lu, lots = 0, []
    for lot in pq.ParquetFile(f).iter_batches(batch_size=131072, columns=['id', 'titre', 'mots', 'sujets', 'type', 'annee', 'cites']):
        ids = pc.cast(pc.utf8_slice_codeunits(lot.column('id'), 1), 'int64').to_numpy(zero_copy_only=False)
        place = np.minimum(np.searchsorted(ids_gardes, ids), len(ids_gardes) - 1)
        garde = np.asarray(ids_gardes[place]) == ids
        lu += lot.num_rows
        if not garde.any():
            continue
        lot = lot.filter(pa.array(garde))
        nb = lot.num_rows
        titre = pc.fill_null(lot.column('titre'), '')
        mots = lot.column('mots')
        joints = pc.fill_null(pc.binary_join(mots, ', '), '')
        avec_mots = pc.greater(pc.fill_null(pc.list_value_length(mots), 0), 0)
        texte = pc.if_else(avec_mots, pc.binary_join_element_wise(titre, joints, ' | '), titre).to_pylist()
        T = np.zeros((nb, 3), dtype=np.int64)                    # thèmes -> indices (n, 3)
        su = lot.column('sujets')
        longueurs = pc.fill_null(pc.list_value_length(su), 0).to_numpy(zero_copy_only=False).astype(np.int64)
        plat = pc.list_flatten(su)
        if len(plat):
            nums = pc.fill_null(pc.cast(pc.utf8_slice_codeunits(plat, 1), 'int32'), 0).to_numpy(zero_copy_only=False)
            parent = np.repeat(np.arange(nb), longueurs)
            pos = np.arange(len(nums)) - np.repeat(np.cumsum(longueurs) - longueurs, longueurs)
            ok = pos < 3
            T[parent[ok], pos[ok]] = num_theme[np.clip(nums[ok], 0, 99999)]
        col = {'id': ids[garde], 'n': np.asarray(n_gardes[place[garde]]).astype(np.int32), 'titre': titre,
               'type': np.array([rang_type.get(x, 2) for x in lot.column('type').to_pylist()], dtype=np.uint8),
               'annee': pc.cast(pc.fill_null(lot.column('annee'), 0), 'int16'), 'cites': pc.fill_null(lot.column('cites'), 0)}
        lots.append((col, _P['mots'].jetons(texte), T))
    return k, lu, lots


def a_placer(fichiers):
    """Reprise : (numéro, fichier d'origine) de ce qui reste à placer. Un fichier déjà placé est gardé, sauf si la liste
    des publications gardées, la carte ou l'élève ont été refaits depuis : l'ancienne place serait fausse."""
    from eleve import F_ELEVE
    return [(k, f) for k, f in enumerate(fichiers) if perime(os.path.join(PLACES, 'oa_%04d.parquet' % k), GARDES, F_CARTE, F_ELEVE, f)]


def oeuvres():
    import collections
    import concurrent.futures
    import pyarrow as pa
    import pyarrow.parquet as pq
    from eleve import Lecteur
    carte, lecteur = Carte(), Lecteur()
    torch = carte.torch
    num_theme = np.zeros(100000, dtype=np.int64)               # 'T12618' -> rang du thème (0 = inconnu)
    for t, r in lecteur.rang.items():
        num_theme[int(t[1:])] = r
    os.makedirs(PLACES, exist_ok=True)
    if not (os.path.exists(F_IDS) and os.path.exists(F_NB)) or os.path.getmtime(F_IDS) < os.path.getmtime(GARDES):
        g = pq.read_table(GARDES)                               # liste des gardées, en tableaux que les processus se partagent
        ids, nbs = g.column('id').to_numpy(), g.column('n').to_numpy()
        ordre = np.argsort(ids, kind='stable')                  # la recherche exige une liste triée
        np.save(F_IDS, ids[ordre])
        np.save(F_NB, nbs[ordre])
        del g, ids, nbs, ordre
    note('%d publications gardées à placer' % len(np.load(F_IDS, mmap_mode='r')))
    fichiers = sorted(glob.glob('brut/openalex/works/*.parquet')) + ([FRAIS] if os.path.exists(FRAIS) else [])
    a_faire = a_placer(fichiers)
    note('%d fichiers à placer sur %d' % (len(a_faire), len(fichiers)))
    taches = iter(a_faire)
    t0, fait, lu, finis = time.time(), 0, 0, 0
    with concurrent.futures.ProcessPoolExecutor(PREPARATEURS, initializer=_preparateur_debut, initargs=(num_theme,)) as bassin:
        attente = collections.deque()

        def remplir():                                          # jamais plus de quelques fichiers d'avance : la mémoire reste bornée
            while len(attente) < PREPARATEURS + 2:
                tache = next(taches, None)
                if tache is None:
                    return
                attente.append(bassin.submit(_preparer, tache))
        remplir()
        while attente:
            k, lu_f, lots = attente.popleft().result()
            remplir()
            chemin = os.path.join(PLACES, 'oa_%04d.parquet' % k)
            ecrivain = None
            for col, X, T in lots:
                V = lecteur.lire_jetons(X, T)
                d, D, cat = carte.placer(V, eleve=True, T=torch.from_numpy(T).cuda())
                del V
                sortie = {'id': col['id'], 'cellule': cellules_affichees(d, D)}
                sortie.update(colonnes_position(d, D))
                sortie.update({'cat': cat, 'type': col['type'], 'annee': col['annee'], 'n': col['n'], 'cites': col['cites'],
                               'theme': T[:, 0].astype(np.uint16),   # rang du thème principal dans la liste de la carte (0 = aucun)
                               'titre': col['titre']})
                table = pa.table(sortie)
                if ecrivain is None:
                    ecrivain = pq.ParquetWriter(chemin + '.tmp', table.schema, compression='zstd')
                ecrivain.write_table(table)
                fait += table.num_rows
            if ecrivain is not None:
                ecrivain.close()
                os.replace(chemin + '.tmp', chemin)            # le fichier n'apparaît que complet
            lu += lu_f
            finis += 1
            if finis % 25 == 0:
                note('%d fichiers faits (jusqu\'au n° %d sur %d) — %d lues, %d placées, %.0f lues par seconde'
                     % (finis, k + 1, len(fichiers), lu, fait, lu / (time.time() - t0)))
    note('terminé : %d publications placées' % fait)


# ---------------------------------------------------------------- étape « moissons »
DRAPEAU_JEU = fichier_de_pause()                           # tant qu'il existe, l'utilisateur joue : rien sur la carte graphique ; '' : pas de pause sur cette machine
VECTEURS = os.path.join(CACHE, 'moissons_vecteurs')
TRANCHE = 10000                                            # textes lus d'un coup (environ 40 s) : le jeu n'attend pas plus longtemps
PAUSE_JEU, TROP_DE_MEMOIRE, ORPHELINE, DISQUE_PLEIN = 3, 4, 5, 6      # codes de sortie de la lecture
CALME = 20 * 60                                            # secondes de suite sans drapeau avant de reprendre : il disparaît 5 à 10 minutes entre deux parties
MEMOIRE_MAX = {'vive_mo': 6144, 'carte_mo': 4096}          # relevées après la première tranche ; au-delà, la lecture s'arrête
DISQUE_MIN = 50                                            # Go à laisser libres sur le disque de brut/_cosmos ; en dessous, arrêt propre. 100 jusqu'au 24/12/2026, pour une lecture de 18 Go


def place_libre():
    return shutil.disk_usage(CACHE).free / 2 ** 30


def attendre_la_fin_du_jeu(vue=False, pas=30):
    """Attend CALME secondes sans partie si une partie est en cours, ou si la lecture vient d'en voir une (« vue ») ; sinon, rien."""
    if vue or en_pause(DRAPEAU_JEU):
        note('attente, rien n\'est gardé sur la carte graphique ; raison : %s' % (
            'partie en cours, %s existe' % en_pause(DRAPEAU_JEU) if en_pause(DRAPEAU_JEU) else
            'la lecture s\'est arrêtée pour une partie, mais %s n\'existe plus (normal si elle vient de finir, à regarder si cette ligne revient)' % DRAPEAU_JEU))
        calme = 0
        while calme < CALME:
            time.sleep(pas)
            calme = 0 if en_pause(DRAPEAU_JEU) else calme + pas
        note('plus de partie depuis %d s : reprise' % CALME)


def textes_moissons(fichier):
    """Les textes d'un moissons.parquet dans l'ordre de ses lignes (« rang » = numéro de ligne), par lots : la mémoire reste bornée."""
    import pyarrow.parquet as pq
    for lot in pq.ParquetFile(fichier).iter_batches(TRANCHE, columns=['titre', 'resume']):
        yield [texte_moisson(a, b) for a, b in zip(lot.column('titre').to_pylist(), lot.column('resume').to_pylist())]


def empreintes_du_fichier(fichier):
    e = [empreintes_moissons(x) for x in textes_moissons(fichier)]
    return np.concatenate(e) if e else np.zeros(0, 'S16')


def lignes_a_lire(voulues):
    """Numéros des lignes à lire : une seule fois chaque texte, et aucun de ceux qui ont déjà leur vecteur."""
    uniques, premieres = np.unique(voulues, return_index=True)
    lues = [e for _, e in vecteurs_lus(CACHE)]
    return np.sort(premieres[~np.isin(uniques, np.concatenate(lues))] if lues else premieres)


def sauver(f, tableau):
    np.save(f[:-4] + '.tmp', tableau)                      # np.save ajoute « .npy »
    os.replace(f[:-4] + '.tmp.npy', f)


def memoire_prise():
    """Plus haut niveau atteint par ce programme, en Mo : mémoire vive, et mémoire réservée sur la carte graphique."""
    import psutil
    m = psutil.Process().memory_info()
    carte = sys.modules['torch'].cuda if 'torch' in sys.modules else None
    return {'vive_mo': round(getattr(m, 'peak_wset', m.rss) / 2 ** 20), 'carte_mo': round(carte.max_memory_reserved() / 2 ** 20) if carte and carte.is_available() else 0}


def lire(parent=None):
    """Lit les textes qui n'ont pas encore de vecteur, tranche par tranche. Rend 0 (tout est lu), PAUSE_JEU, TROP_DE_MEMOIRE, DISQUE_PLEIN ou
    ORPHELINE (« parent », le programme qui l'a lancée, n'existe plus : elle ne continue pas seule sur la carte graphique).
    Une tranche compte quand ses empreintes sont écrites, après ses vecteurs : une coupure ne laisse rien de faux."""
    import psutil
    try:
        parent = parent and psutil.Process(parent)
    except psutil.NoSuchProcess:
        return ORPHELINE
    lignes = lignes_a_lire(empreintes_du_fichier(MOISSONS))
    if not len(lignes):
        return 0
    os.makedirs(VECTEURS, exist_ok=True)
    note(len(lignes), 'textes à lire par le grand modèle')
    modele, attente, base_ligne, fait, t0 = None, [], 0, 0, time.time()
    for textes in textes_moissons(MOISSONS):
        a, b = np.searchsorted(lignes, [base_ligne, base_ligne + len(textes)])
        attente += [textes[l - base_ligne] for l in lignes[a:b]]
        base_ligne += len(textes)
        while len(attente) >= TRANCHE or (attente and b == len(lignes)):
            if en_pause(DRAPEAU_JEU):
                return PAUSE_JEU
            if parent and not parent.is_running():         # vrai seulement pour ce programme-là, pas pour un autre qui aurait repris son numéro
                note('le programme « moissons » a été arrêté : la lecture s\'arrête aussi')
                return ORPHELINE
            if place_libre() < DISQUE_MIN:
                note('il reste %.0f Go libres, moins que les %d à garder : arrêt, ce qui est lu est gardé' % (place_libre(), DISQUE_MIN))
                return DISQUE_PLEIN
            lot, attente = attente[:TRANCHE], attente[TRANCHE:]
            modele = modele or Modele()
            V = modele.plonger(lot, lot=128, longueur=LONGUEUR_MOISSON, bavard=False)
            pris = [int(os.path.basename(x)[3:10]) for x in glob.glob(os.path.join(VECTEURS, 'lu_*.npy'))]
            f = os.path.join(VECTEURS, 'lu_%07d_%d.npy' % (max(pris, default=-1) + 1, os.getpid()))     # jamais un nom déjà pris, même par une autre lecture
            sauver(f, V)
            sauver(f[:-4] + '.empreintes.npy', empreintes_moissons(lot))
            fait += len(lot)
            note('  moissons lues : %d / %d (%.0f par seconde)' % (fait, len(lignes), fait / max(time.time() - t0, 0.001)))
            if fait == len(lot):                           # première tranche de ce programme
                m = memoire_prise()
                note('  mémoire la plus haute : %(vive_mo)d Mo vive, %(carte_mo)d Mo sur la carte graphique' % m)
                if any(m[x] > MEMOIRE_MAX[x] for x in m):
                    note('  plus que prévu %s : arrêt, la tranche lue est gardée' % MEMOIRE_MAX)
                    return TROP_DE_MEMOIRE
    return 0


def lancer_lecture():
    """La lecture dans un programme à part : quand il finit, la carte graphique est rendue en entier."""
    import subprocess
    return subprocess.run([sys.executable, os.path.abspath(__file__), 'lire', str(os.getpid())]).returncode


def rassembler(voulues):
    """moissons_vecteurs.npy : la ligne i est le vecteur de la ligne i de moissons.parquet, retrouvé par l'empreinte de son texte."""
    f_vec, f_ordre = os.path.join(CACHE, 'moissons_vecteurs.npy'), os.path.join(CACHE, 'moissons_vecteurs_ordre.npy')
    if os.path.exists(f_vec) and os.path.exists(f_ordre) and np.array_equal(np.load(f_ordre), voulues):
        return np.load(f_vec, mmap_mode='r')
    if os.path.exists(f_ordre):
        os.remove(f_ordre)                                 # écrit ici ; remis à la fin, quand les vecteurs sont en place
    ordre = np.argsort(voulues, kind='stable')
    triees, restent, E = voulues[ordre], np.ones(len(voulues), bool), None
    for f, e in vecteurs_lus(CACHE):
        V = np.load(f, mmap_mode='r')
        if E is None:
            if place_libre() - len(voulues) * V.shape[1] * 2 / 2 ** 30 < DISQUE_MIN:
                sys.exit('tout est lu, mais ranger les vecteurs laisserait moins de %d Go libres : faire de la place, puis relancer « moissons »' % DISQUE_MIN)
            E = np.lib.format.open_memmap(f_vec + '.tmp', mode='w+', dtype=np.float16, shape=(len(voulues), V.shape[1]))
        a, b = np.searchsorted(triees, e, 'left'), np.searchsorted(triees, e, 'right')
        source = np.repeat(np.arange(len(e)), b - a)       # un texte peut servir à plusieurs lignes
        if not len(source):
            continue
        cible = ordre[np.repeat(a, b - a) + np.arange(len(source)) - np.repeat(np.cumsum(b - a) - (b - a), b - a)]
        E[cible] = np.asarray(V)[source]
        restent[cible] = False
    if restent.any():
        sys.exit('%d moissons sans vecteur : relancer « moissons »' % restent.sum())
    E.flush()
    del E
    os.replace(f_vec + '.tmp', f_vec)
    sauver(f_ordre, voulues)
    return np.load(f_vec, mmap_mode='r')


def moissons():
    date_source = os.path.getmtime(MOISSONS)
    voulues = empreintes_du_fichier(MOISSONS)              # ordre du fichier : « rang » = numéro de ligne
    n = len(voulues)
    note('%d moissons, %d textes à lire' % (n, len(lignes_a_lire(voulues))))
    refait = 'moissons.parquet a été refait pendant la lecture : relancer « moissons » (ce qui est lu est gardé)'
    reste, code = len(lignes_a_lire(voulues)), 0
    while reste:
        attendre_la_fin_du_jeu(vue=code == PAUSE_JEU)      # le drapeau a pu disparaître pendant que la lecture s'arrêtait
        code = lancer_lecture()
        if os.path.getmtime(MOISSONS) != date_source:      # la lecture a suivi le nouveau fichier : l'ancien n'avancera plus
            sys.exit(refait)
        if code not in (0, PAUSE_JEU):
            sys.exit(code)
        avant, reste = reste, len(lignes_a_lire(voulues))
        if code == 0 and reste >= avant:
            sys.exit('la lecture dit avoir fini, mais il reste %d textes sans vecteur utilisable : voir les fichiers de %s' % (reste, VECTEURS))
    E = rassembler(voulues)
    if os.path.getmtime(MOISSONS) != date_source:
        sys.exit(refait)
    if not os.path.exists(F_CARTE):
        sys.exit('moissons lues ; la carte n\'existe pas encore : lancer « ancres » puis relancer « moissons »')
    attendre_la_fin_du_jeu()
    carte = Carte()
    d, D, cat = [], [], []
    for a in range(0, n, 65536):
        x = carte.placer(carte.recentrer(E[a:a + 65536]))
        d.append(x[0]); D.append(x[1]); cat.append(x[2])
    d, D, cat = np.concatenate(d), np.concatenate(D), np.concatenate(cat)
    col = {'rang': np.arange(n, dtype=np.int32), 'cellule': cellules_affichees(d, D), 'cat': cat}
    col.update(colonnes_position(d, D))
    ecrire_places('moissons.parquet', col)
    note('%d moissons placées ; distance médiane %.2f' % (n, float(np.median(d))))


def adopter(ancien, essais=1000, seuil=0.99):
    """Donne leurs empreintes aux vecteurs déjà lus : tranche_NNNNNNN.npy tient les lignes NNNNNNN et suivantes d'« ancien ».
    Avant, des textes tirés dans chaque tranche sont relus : un seul vecteur trop différent (ressemblance sous le seuil) et rien
    n'est écrit."""
    tranches = [(int(os.path.basename(f)[8:15]), f) for f in sorted(glob.glob(os.path.join(VECTEURS, 'tranche_*.npy')))
                if not f.endswith('.empreintes.npy') and not os.path.exists(f[:-4] + '.empreintes.npy')]
    if not tranches:
        return note('rien à adopter')
    if en_pause(DRAPEAU_JEU):
        sys.exit('partie en cours : à relancer après')
    if not os.path.exists(ancien):
        sys.exit('%s n\'existe pas' % ancien)
    vieilles, dater = [f for _, f in tranches if perime(f, ancien)], lambda f: time.strftime('%d/%m/%Y %H:%M', time.localtime(os.path.getmtime(f)))
    if vieilles:
        sys.exit('%s (%s) est plus récent que %d tranches sur %d (%s) : rien n\'est adopté.\nSi c\'est une copie du fichier qui a servi à les lire, elle a pris la date du jour : '
                 'la refaire avec « cp -p », qui garde la date.\nSinon, ce n\'est pas ce fichier-là, et ses textes ne vont pas avec ces vecteurs.'
                 % (ancien, dater(ancien), len(vieilles), len(tranches), dater(vieilles[0])))
    hasard, tires, tous, base_ligne = np.random.default_rng(20261223), [], [], 0
    longueurs = {a: len(np.load(f, mmap_mode='r')) for a, f in tranches}
    par_tranche = -(-essais // len(tranches))
    voulues = {a + int(l): (f, int(l)) for a, f in tranches for l in hasard.choice(longueurs[a], min(par_tranche, longueurs[a]), replace=False)}
    for textes in textes_moissons(ancien):
        tous.append(empreintes_moissons(textes))
        tires += [(voulues[l], textes[l - base_ligne]) for l in range(base_ligne, base_ligne + len(textes)) if l in voulues]
        base_ligne += len(textes)
    if any(a + longueurs[a] > base_ligne for a, _ in tranches):
        sys.exit('%s n\'a que %d lignes, moins que les tranches : ce n\'est pas le fichier qui a servi à les lire' % (ancien, base_ligne))
    neufs = Modele().plonger([x for _, x in tires], lot=128, longueur=LONGUEUR_MOISSON, bavard=False).astype(np.float32)
    vieux = np.stack([np.load(f, mmap_mode='r')[l] for (f, l), _ in tires]).astype(np.float32)
    s = (neufs * vieux).sum(1) / np.linalg.norm(neufs, axis=1) / np.linalg.norm(vieux, axis=1)
    note('%d textes relus : ressemblance avec l\'ancien vecteur, la plus basse %.5f, médiane %.5f' % (len(s), s.min(), np.median(s)))
    if not s.min() >= seuil:
        sys.exit('%d textes sur %d ne redonnent pas leur ancien vecteur : rien n\'est adopté' % ((~(s >= seuil)).sum(), len(s)))
    tous = np.concatenate(tous)
    for a, f in tranches:
        sauver(f[:-4] + '.empreintes.npy', tous[a:a + longueurs[a]])
    note('%d vecteurs adoptés, dans %d tranches ; mémoire la plus haute : %s' % (sum(longueurs.values()), len(tranches), memoire_prise()))


if __name__ == '__main__':
    etapes = {'ancres': ancres, 'sujets': sujets, 'oeuvres': oeuvres, 'moissons': moissons}
    if len(sys.argv) > 1 and sys.argv[1] in etapes:
        etapes[sys.argv[1]]()
    elif sys.argv[1:2] == ['lire']:                        # lancé par « moissons »
        sys.exit(lire(*[int(x) for x in sys.argv[2:3]]))
    elif sys.argv[1:2] == ['adopter'] and len(sys.argv) == 3:
        adopter(sys.argv[2])
    else:
        print(__doc__)

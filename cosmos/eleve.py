# -*- coding: utf-8 -*-
"""L'élève : un petit modèle rapide qui imite le grand modèle de langue, pour placer des centaines de
millions de publications en une heure au lieu de plusieurs jours.

Pourquoi : l'essai (essai_methode.py) a montré que fabriquer le vecteur d'une publication à partir de ses
thèmes et mots-clés ne suit le grand modèle qu'à moitié. L'élève, lui, lit les MOTS du titre et des mots-clés
(plus les thèmes) et apprend, sur un gros échantillon lu par le grand modèle, à rendre le même vecteur.

  exemples   tire un échantillon de publications et fait lire « titre | mots-clés » au grand modèle
  apprendre  entraîne l'élève sur ces exemples et mesure sa fidélité sur des publications qu'il n'a jamais vues
  essai-mots vérifie que le découpage rapide (MotsConnus) rend la même chose que le découpeur du modèle

Usage, depuis la racine du dépôt :
  cosmos\\_venv\\Scripts\\python.exe cosmos\\eleve.py exemples [un_sur]     (un_sur = 330 : une publication sur 330)
  cosmos\\_venv\\Scripts\\python.exe cosmos\\eleve.py apprendre
"""
import itertools
import os
import sys
import time

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from outils import CACHE, CLE_TITRE, REGLAGES, Modele, base, lire_themes, note  # noqa: E402

F_EX = os.path.join(CACHE, 'eleve_exemples.parquet').replace('\\', '/')
F_CIBLES = os.path.join(CACHE, 'eleve_cibles.npy')
F_ELEVE = os.path.join(CACHE, 'eleve.pt')
JETONS = 48                                                    # longueur lue par l'élève (titre + mots-clés)
# Texte lu pour une publication (expression SQL) : le titre, puis ses mots-clés.
TEXTE = "titre || CASE WHEN len(mots) > 0 THEN ' | ' || array_to_string(mots, ', ') ELSE '' END"


def lire_exemples():
    """Les exemples dans l'ordre exact du fichier (le même ordre que les vecteurs de eleve_cibles.npy).
    Lu avec pyarrow : duckdb, réglé pour la vitesse, ne garantit pas l'ordre des lignes."""
    import pyarrow.parquet as pq
    t = pq.read_table(F_EX, columns=['texte', 'sujets'])
    return t.column('texte').to_pylist(), t.column('sujets').to_pylist()


def exemples(un_sur):
    if not os.path.exists(F_EX) or os.path.getsize(F_EX) == 0:
        con = base()
        con.sql("SET threads=6; SET memory_limit='8GB'")
        note("tirage d'une publication sur", un_sur)
        con.sql(f"""COPY (
            SELECT id, texte, sujets FROM (
              SELECT id, {TEXTE} AS texte, sujets, sujet, {CLE_TITRE} AS cle
              FROM read_parquet('brut/openalex/works/*.parquet') WHERE titre IS NOT NULL AND hash(id) % {un_sur} = 5)
            WHERE len(cle) >= 4
            QUALIFY row_number() OVER (PARTITION BY hash(cle), sujet ORDER BY id) = 1
          ) TO '{F_EX}' (FORMAT parquet)""")
        con.close()
    else:
        note('échantillon déjà tiré, gardé tel quel (« un_sur » ignoré) : supprimer', F_EX, 'pour en tirer un autre')
    textes, _ = lire_exemples()
    note(len(textes), 'exemples ; lecture par le grand modèle')
    cibles = Modele().plonger(textes, lot=256, longueur=96)
    np.save(F_CIBLES, cibles)
    note('écrit', F_CIBLES)


def jetons(tok, textes):
    """Textes -> tableau d'entiers (nombre de textes, JETONS) ; 1 = case vide (jeton de remplissage du modèle).
    Passe par le moteur de découpage lui-même : même résultat que l'appel habituel, deux à trois fois plus vite."""
    moteur = tok.backend_tokenizer
    if not getattr(tok, 'regle_pour_eleve', False):            # réglé une fois : ce découpeur ne sert qu'à l'élève
        moteur.enable_truncation(max_length=JETONS)
        moteur.enable_padding(length=JETONS, pad_id=1, pad_token='<pad>')
        tok.regle_pour_eleve = True
    if not len(textes):
        return np.zeros((0, JETONS), dtype=np.int32)
    return np.array([e.ids for e in moteur.encode_batch(textes, add_special_tokens=False)], dtype=np.int32)


class MotsConnus:
    """Découpage en mots « par mémoire » : même résultat que jetons(), bien plus vite.
    Le découpeur du modèle traite chaque mot (suite de caractères sans espace) indépendamment de ses voisins :
    on ne lui demande donc chaque mot qu'une seule fois, on retient ses morceaux, et on recolle.
    La mémoire est vidée quand elle dépasse « limite » mots (les mots rares sont innombrables)."""

    def __init__(self, tok, limite=3000000):
        self.moteur = tok.backend_tokenizer
        self.moteur.no_truncation()
        self.moteur.no_padding()
        self.limite = limite
        self.vider()

    def vider(self):
        self.rang = {}                                          # mot -> rang
        self.debuts = np.zeros(1 << 16, dtype=np.int64)         # rang -> place de ses morceaux dans self.plat
        self.nbs = np.zeros(1 << 16, dtype=np.int32)            # rang -> nombre de morceaux
        self.plat = np.zeros(1 << 18, dtype=np.int32)           # tous les morceaux, bout à bout
        self.rempli = 0

    def _retenir(self, nouveaux):
        listes = [e.ids[:JETONS] for e in self.moteur.encode_batch(nouveaux, add_special_tokens=False)]
        nbs = np.fromiter(map(len, listes), dtype=np.int32, count=len(listes))
        r0, total = len(self.rang), int(nbs.sum())
        while r0 + len(nouveaux) > len(self.nbs):
            self.debuts, self.nbs = np.concatenate([self.debuts, np.zeros_like(self.debuts)]), np.concatenate([self.nbs, np.zeros_like(self.nbs)])
        while self.rempli + total > len(self.plat):
            self.plat = np.concatenate([self.plat, np.zeros_like(self.plat)])
        self.nbs[r0:r0 + len(nouveaux)] = nbs
        self.debuts[r0:r0 + len(nouveaux)] = self.rempli + np.cumsum(nbs) - nbs
        self.plat[self.rempli:self.rempli + total] = np.fromiter(itertools.chain.from_iterable(listes), dtype=np.int32, count=total)
        self.rempli += total
        self.rang.update(zip(nouveaux, range(r0, r0 + len(nouveaux))))

    def jetons(self, textes):
        n = len(textes)
        X = np.ones((n, JETONS), dtype=np.int32)
        if len(self.rang) > self.limite:
            self.vider()
        listes = [x.split() for x in textes]
        longueurs = np.fromiter(map(len, listes), dtype=np.int64, count=n)
        plats = list(itertools.chain.from_iterable(listes))
        if not plats:
            return X
        idx = np.fromiter(map(self.rang.get, plats, itertools.repeat(-1)), dtype=np.int64, count=len(plats))
        manque = np.flatnonzero(idx < 0).tolist()
        if manque:
            self._retenir(list(dict.fromkeys(plats[i] for i in manque)))
            idx[manque] = np.fromiter((self.rang[plats[i]] for i in manque), dtype=np.int64, count=len(manque))
        nb = self.nbs[idx].astype(np.int64)                     # morceaux de chaque mot
        fin = np.cumsum(nb)
        premier = np.cumsum(longueurs) - longueurs              # premier mot de chaque texte
        avant = np.concatenate([[0], fin])[premier]             # morceaux écrits avant le début de chaque texte
        ligne = np.repeat(np.arange(n), longueurs)              # texte de chaque mot
        pos = (fin - nb) - avant[ligne]                         # place du premier morceau du mot dans son texte
        garde = (pos < JETONS) & (nb > 0)
        pos, ligne, deb = pos[garde], ligne[garde], self.debuts[idx[garde]]
        nbk = np.minimum(nb[garde], JETONS - pos)               # le texte est coupé à JETONS morceaux
        rep = np.repeat(np.arange(len(nbk)), nbk)
        o = np.arange(int(nbk.sum())) - np.repeat(np.cumsum(nbk) - nbk, nbk)
        X[ligne[rep], pos[rep] + o] = self.plat[deb[rep] + o]
        return X


def essai_mots(nombre=300000):
    """Contrôle : le découpage rapide doit rendre exactement les mêmes jetons que le découpeur du modèle."""
    from transformers import AutoTokenizer
    textes = lire_exemples()[0][:nombre]
    t0 = time.time()
    A = jetons(AutoTokenizer.from_pretrained(REGLAGES['modele']), textes)
    t1 = time.time()
    rapide = MotsConnus(AutoTokenizer.from_pretrained(REGLAGES['modele']))
    B = np.concatenate([rapide.jetons(textes[a:a + 100000]) for a in range(0, len(textes), 100000)])
    t2 = time.time()
    B2 = np.concatenate([rapide.jetons(textes[a:a + 100000]) for a in range(0, len(textes), 100000)])
    t3 = time.time()
    differents = int((A != B).any(axis=1).sum())
    note('découpeur du modèle : %.0f textes/s ; découpage rapide : %.0f textes/s au premier passage, %.0f quand les mots sont connus'
         % (len(textes) / (t1 - t0), len(textes) / (t2 - t1), len(textes) / (t3 - t2)))
    note('%d textes sur %d découpés différemment ; %d mots retenus ; second passage identique : %s'
         % (differents, len(textes), len(rapide.rang), bool((B == B2).all())))
    for i in np.flatnonzero((A != B).any(axis=1))[:3]:
        print('   ', repr(textes[i][:150]))


def fabriquer(torch, vocabulaire, nb_themes, dim):
    nn = torch.nn

    class Eleve(nn.Module):
        """Moyenne pondérée des vecteurs des mots (poids appris : un mot rare compte plus qu'un « the »),
        à laquelle s'ajoutent les vecteurs des thèmes, puis deux couches pour rendre le vecteur du grand modèle."""

        def __init__(self):
            super().__init__()
            self.mots = nn.EmbeddingBag(vocabulaire, dim, mode='sum', padding_idx=1, sparse=True)
            self.poids = nn.Embedding(vocabulaire, 1, padding_idx=1, sparse=True)
            self.themes = nn.Embedding(nb_themes + 1, dim, padding_idx=0, sparse=True)
            self.suite = nn.Sequential(nn.Linear(dim, 2048), nn.GELU(), nn.Linear(2048, dim))

        def forward(self, ids, th):
            p = torch.nn.functional.softplus(self.poids(ids)).squeeze(-1) * (ids != 1)
            v = self.mots(ids, per_sample_weights=p) / p.sum(1, keepdim=True).clamp(min=1e-6)
            v = v + self.themes(th).sum(1)
            return v + self.suite(v)

    return Eleve()


def indices_themes(listes, rang):
    """Listes de thèmes ('T12618', …) -> tableau (nombre, 3) d'indices ; 0 = pas de thème."""
    T = np.zeros((len(listes), 3), dtype=np.int64)
    for k, l in enumerate(listes):
        if l:
            for r, t in enumerate(l[:3]):
                T[k, r] = rang.get(t, 0)
    return T


class Lecteur:
    """L'élève prêt à l'emploi : textes (+ thèmes) -> vecteurs recentrés de norme 1, sur la carte graphique."""

    def __init__(self):
        import torch
        from transformers import AutoTokenizer
        self.torch = torch
        e = torch.load(F_ELEVE, weights_only=True)
        self.tok = AutoTokenizer.from_pretrained(REGLAGES['modele'])
        self.themes = e['themes']
        self.rang = {t: i + 1 for i, t in enumerate(self.themes)}
        self.mod = fabriquer(torch, e['vocabulaire'], len(self.themes), e['dim']).cuda()
        self.mod.load_state_dict(e['etat'])
        self.mod.eval()
        self.mu, self.centre, self.mesures = e['mu'].numpy(), e['centre'].numpy(), e['mesures']

    def lire(self, textes, T=None):
        """textes : liste de chaînes ; T : tableau (n, 3) d'indices de thèmes, ou None. Rend un tenseur (n, dimension)."""
        return self.lire_jetons(jetons(self.tok, textes), T)

    def lire_jetons(self, X, T=None, lot=4096):
        """X : tableau de jetons (voir jetons()). Par lots de 4096 : au-delà, la mémoire de la carte graphique ne suffit plus."""
        torch = self.torch
        X = torch.from_numpy(np.asarray(X).astype(np.int64))
        T = torch.zeros((len(X), 3), dtype=torch.int64) if T is None else torch.from_numpy(T)
        sorties = []
        with torch.inference_mode():
            for a in range(0, len(X), lot):
                v = self.mod(X[a:a + lot].cuda(non_blocking=True), T[a:a + lot].cuda(non_blocking=True))
                sorties.append(torch.nn.functional.normalize(v, dim=-1))
        return torch.cat(sorties)


def apprendre():
    import torch
    from transformers import AutoModel, AutoTokenizer
    textes, sujets = lire_exemples()
    cibles = np.load(F_CIBLES)                                 # demi-précision : 2 Go pour un million d'exemples
    n = len(textes)
    assert len(cibles) == n, 'exemples et vecteurs ne correspondent pas : relancer « exemples »'
    note(n, 'exemples')
    liste_t = sorted(lire_themes())
    rang = {t: i + 1 for i, t in enumerate(liste_t)}           # 0 = pas de thème
    tok = AutoTokenizer.from_pretrained(REGLAGES['modele'])
    t0 = time.time()
    X = np.concatenate([jetons(tok, textes[a:a + 200000]) for a in range(0, n, 200000)])
    note('découpage en mots : %.0f textes par seconde' % (n / (time.time() - t0)))
    T = indices_themes(sujets, rang)

    mu = np.zeros(cibles.shape[1], dtype=np.float64)           # sens moyen d'une publication : retiré partout
    for a in range(0, n, 100000):
        mu += cibles[a:a + 100000].astype(np.float64).sum(0)
    mu = (mu / n).astype(np.float32)
    Y = np.empty_like(cibles)
    for a in range(0, n, 100000):
        y = cibles[a:a + 100000].astype(np.float32) - mu
        Y[a:a + 100000] = (y / (np.linalg.norm(y, axis=1, keepdims=True) + 1e-9)).astype(np.float16)
    del cibles
    centre = Modele().plonger(REGLAGES['centre']['phrases']).astype(np.float32).mean(0) - mu
    centre /= np.linalg.norm(centre)

    nb_essai = min(20000, n // 10)                             # publications mises de côté : jamais vues à l'entraînement
    Xe, Te = torch.from_numpy(X[:nb_essai].astype(np.int64)).cuda(), torch.from_numpy(T[:nb_essai]).cuda()
    Ye = torch.from_numpy(Y[:nb_essai]).cuda().float()
    Xa, Ta, Ya = torch.from_numpy(X[nb_essai:].astype(np.int64)), torch.from_numpy(T[nb_essai:]), torch.from_numpy(Y[nb_essai:])

    eleve = fabriquer(torch, len(tok), len(liste_t), Y.shape[1]).cuda()
    # départ : les vecteurs de mots du grand modèle lui-même (il connaît déjà le sens de chaque mot, dans toutes les langues)
    grand = AutoModel.from_pretrained(REGLAGES['modele'], use_safetensors=True)
    with torch.no_grad():
        eleve.mots.weight.copy_(grand.embeddings.word_embeddings.weight[:len(tok)])
        eleve.poids.weight.fill_(0.5)
    del grand
    creux = torch.optim.SparseAdam(list(eleve.mots.parameters()) + list(eleve.poids.parameters()) + list(eleve.themes.parameters()), lr=2e-3)
    dense = torch.optim.Adam(eleve.suite.parameters(), lr=5e-4)
    c = torch.from_numpy(centre).cuda()

    def mesurer():
        eleve.eval()
        with torch.no_grad():
            P = torch.cat([torch.nn.functional.normalize(eleve(Xe[a:a + 4096], Te[a:a + 4096]), dim=-1) for a in range(0, nb_essai, 4096)])
            ressemblance = float((P * Ye).sum(1).mean())
            dP, dY = (1 - P @ c).cpu().numpy(), (1 - Ye @ c).cpu().numpy()
            rg = lambda x: np.argsort(np.argsort(x))
            accord = float(np.corrcoef(rg(dP), rg(dY))[0, 1])
            q = torch.arange(0, nb_essai, max(1, nb_essai // 1500)).cuda()
            vY = (Ye[q] @ Ye.T).topk(11, dim=1).indices[:, 1:]
            vP = (P[q] @ P.T).topk(11, dim=1).indices[:, 1:]
            communs = float(np.mean([len(set(a.tolist()) & set(b.tolist())) / 10 for a, b in zip(vY, vP)]))
        eleve.train()
        return accord, ressemblance, communs

    note('avant entraînement : rang distance %.3f | ressemblance %.3f | voisins communs %.3f' % mesurer())
    lot, tours = 2048, 8
    pas_total, pas = tours * (len(Xa) // lot), 0
    for tour in range(tours):
        ordre = torch.randperm(len(Xa))
        for a in range(0, len(Xa) - lot + 1, lot):
            idx = ordre[a:a + lot]
            x, t, y = Xa[idx].cuda(non_blocking=True), Ta[idx].cuda(non_blocking=True), Ya[idx].cuda(non_blocking=True).float()
            f = 0.5 * (1 + np.cos(np.pi * pas / pas_total))    # le pas d'apprentissage décroît doucement
            creux.param_groups[0]['lr'], dense.param_groups[0]['lr'] = 2e-3 * f + 1e-5, 5e-4 * f + 1e-6
            p = torch.nn.functional.normalize(eleve(x, t), dim=-1)
            # ressembler au vecteur du grand modèle, et surtout tomber juste sur la distance au centre (l'axe principal de la carte)
            perte = (1 - (p * y).sum(-1)).mean() + 8.0 * ((p @ c) - (y @ c)).pow(2).mean()
            creux.zero_grad(); dense.zero_grad()
            perte.backward()
            creux.step(); dense.step()
            pas += 1
        note('tour %d : perte %.4f | rang distance %.3f | ressemblance %.3f | voisins communs %.3f' % ((tour + 1, float(perte)) + mesurer()))
    torch.save({'etat': eleve.state_dict(), 'themes': liste_t, 'mu': torch.from_numpy(mu), 'centre': torch.from_numpy(centre),
                'vocabulaire': len(tok), 'dim': int(Y.shape[1]), 'mesures': list(mesurer()), 'exemples': n}, F_ELEVE)
    note('écrit', F_ELEVE)


if __name__ == '__main__':
    if len(sys.argv) > 1 and sys.argv[1] == 'exemples':
        exemples(int(sys.argv[2]) if len(sys.argv) > 2 else 330)
    elif len(sys.argv) > 1 and sys.argv[1] == 'apprendre':
        apprendre()
    elif len(sys.argv) > 1 and sys.argv[1] == 'essai-mots':
        essai_mots()
    else:
        print(__doc__)

# -*- coding: utf-8 -*-
"""Outils communs aux scripts du cosmos : chemins, réglages, modèle de langue, lecture des tables OpenAlex.

Tout ce qui est lourd (modèle de langue, fichiers de travail) vit dans le dépôt, sous brut/.
"""
import glob
import gzip
import json
import os
import re
import time

ICI = os.path.dirname(os.path.abspath(__file__))
RACINE = os.path.dirname(ICI)
CACHE = os.path.join(RACINE, 'brut', '_cosmos')                 # créé au premier écrit (base(), carte.py), jamais à l'import
OPENALEX = os.path.join(RACINE, 'brut', 'openalex')
os.environ.setdefault('HF_HOME', os.path.join(RACINE, 'brut', '_modeles'))
os.environ.setdefault('HF_HUB_DISABLE_SYMLINKS_WARNING', '1')
os.environ.setdefault('TOKENIZERS_PARALLELISM', 'true')

REGLAGES = json.load(open(os.path.join(ICI, 'reglages.json'), encoding='utf-8'))

# Clé de dédoublonnage d'un titre (expression SQL pour duckdb, la colonne s'appelle « titre ») :
# sans accents ni majuscules, chaque suite de chiffres remplacée par 0, puis seuls les lettres et les 0 sont gardés.
# « LHD bolo #199908.1 » et « LHD bolo #137408.2 » donnent la même clé ; deux écritures d'un même titre aussi.
CLE_TITRE = "regexp_replace(regexp_replace(lower(strip_accents(titre)), '[0-9]+', '0', 'g'), '[^\\p{L}0]+', '', 'g')"


def note(*a):
    print(time.strftime('[%H:%M:%S]'), *a, flush=True)


def fichier_de_pause():
    """Le fichier qui, tant qu'il existe, demande à cette machine de ne rien lire ni calculer de lourd : la première ligne de brut/_pause.txt (hors du dépôt, propre à chaque
    machine) en donne le chemin entier. '' s'il n'y en a pas : rien n'attend. Un _pause.txt vide ou illisible : comme s'il n'y en avait pas."""
    try:
        with open(os.path.join(RACINE, 'brut', '_pause.txt'), encoding='utf-8-sig') as f:
            dit = f.readline(4096).strip()
    except (OSError, ValueError):
        return ''
    return dit if os.path.isabs(dit) else ''                     # « . » existe toujours : tout attendrait sans fin


def en_pause(fichier):
    """Faut-il céder la machine ? Rend celui des fichiers de pause qui existe, ou ''. Il y en a deux au plus : celui de la machine, et celui que nomme COSMOS_PAUSE, qui s'y ajoute."""
    return next((f for f in (fichier, os.environ.get('COSMOS_PAUSE', '')) if os.path.exists(f)), '')


def perime(fichier, *sources):
    """Vrai si le fichier manque, ou si l'une de ses sources a été refaite après lui : une reprise ne doit pas le garder."""
    return not os.path.exists(fichier) or any(os.path.exists(s) and os.path.getmtime(s) > os.path.getmtime(fichier) for s in sources)


def base():
    """Connexion duckdb réglée pour cette machine (32 Go de mémoire, fichiers temporaires sur E)."""
    import duckdb
    os.makedirs(CACHE, exist_ok=True)                            # les étapes qui appellent base() y écrivent ensuite
    os.makedirs(os.path.join(RACINE, 'brut', '_duck_tmp'), exist_ok=True)
    con = duckdb.connect()
    tmp = os.path.join(RACINE, 'brut', '_duck_tmp').replace('\\', '/')
    con.sql(f"SET threads=14; SET memory_limit='20GB'; SET temp_directory='{tmp}'; SET preserve_insertion_order=false")
    return con


def lire_gz(dossier):
    """Lit une table OpenAlex (fichiers .gz d'une ligne JSON par entrée). Rend un itérateur de dictionnaires."""
    for f in sorted(glob.glob(os.path.join(OPENALEX, dossier, '*.gz'))):
        with gzip.open(f, 'rt', encoding='utf-8') as g:
            for ligne in g:
                if ligne.strip():
                    yield json.loads(ligne)


def lire_themes():
    """Les thèmes OpenAlex : {'T12618': {'nom', 'texte', 'champ', 'domaine'}}. Le texte sert au modèle de langue."""
    themes = {}
    for j in lire_gz('topics'):
        cle = j['id'].rsplit('/', 1)[-1]
        mots = j.get('legacy_keywords') or '; '.join(k if isinstance(k, str) else k.get('display_name', '') for k in (j.get('keywords') or []))
        themes[cle] = {
            'nom': j['display_name'],
            'texte': ' '.join(x for x in [j['display_name'] + '.', j.get('description') or '', ('Keywords: ' + mots) if mots else ''] if x),
            'sous_champ': (j.get('subfield') or {}).get('display_name', ''),
            'champ': (j.get('field') or {}).get('display_name', ''),
            'domaine': (j.get('domain') or {}).get('display_name', ''),
        }
    return themes


_CLES = [c['cle'] for c in REGLAGES['constellations']]
_TYPES = list(REGLAGES['types'].keys())


# ---------------------------------------------------------------- lecture des sujets
def lire_niches():
    niches = {}
    chemin = os.path.join(RACINE, 'niches.txt')
    if os.path.exists(chemin):
        for ligne in open(chemin, encoding='utf-8'):
            m = re.match(r'^c(\d{3}) \| ([^|]*) \| ([^|]*)', ligne)
            if m:
                niches[int(m.group(1))] = m.group(3).strip()
    return niches


def lire_sujets():
    sujets, vus = [], set()
    for f in sorted(glob.glob(os.path.join(RACINE, 'data', 'c[0-9][0-9][0-9].json'))):
        niche = int(os.path.basename(f)[1:4])
        try:
            doc = json.load(open(f, encoding='utf-8-sig'))
            if not isinstance(doc, dict):
                raise ValueError('un objet {"sujets": […]} est attendu')
        except Exception as e:  # un fichier cassé ne doit pas arrêter la carte
            note('ALERTE fichier illisible :', os.path.basename(f), e)
            continue
        for i, s in enumerate(doc.get('sujets') or []):
            if not isinstance(s, dict):
                note('ALERTE sujet illisible :', os.path.basename(f), 'n°', i + 1)
                continue
            def t(cle):
                v = s.get(cle)
                return re.sub(r'\s+', ' ', str(v)).strip() if v is not None else ''
            nom = t('nom')
            if not nom:
                continue
            ident = t('id') or 'c%03d-%02d' % (niche, i + 1)
            if ident in vus:
                ident = '%s~%d' % (ident, i)
            vus.add(ident)
            const = t('constellation')
            typ = t('type_source')
            src = s.get('sources') if isinstance(s.get('sources'), list) else []
            sujets.append({
                'id': ident, 'niche': niche, 'nom': nom,
                'cat': _CLES.index(const) if const in _CLES else _CLES.index('humain'),
                'type': _TYPES.index(typ) if typ in _TYPES else _TYPES.index('autre'),
                'sous': t('sous_domaine'), 'resume': t('resume'), 'methode': t('methode_cle'),
                'porteur': t('porteur'), 'date': t('date_source'), 'lien': t('idee_lien'),
                'sources': [str(u).strip() for u in src if re.match(r'^https?://', str(u).strip())][:4],
            })
    return sujets


def texte_sujet(s):
    return ' '.join(x for x in [s['nom'] + '.', (s['sous'] + '.') if s['sous'] else '', s['resume'], s['methode']] if x)


def texte_moisson(titre, resume):
    """Texte d'une fiche moissonnée lu par le modèle : le titre, puis le début du résumé."""
    r = (resume or '').strip()
    return (titre or '').strip() + ('. ' + r[:400] if len(r) > 40 else '')


# Vecteurs des moissons déjà lus (brut/_cosmos/moissons_vecteurs/) : X.npy = les vecteurs, X.empreintes.npy = l'empreinte du texte
# de chaque ligne. Un vecteur est retrouvé par ce texte, jamais par un numéro de ligne ni par un identifiant de fiche.
LONGUEUR_MOISSON = 192                                         # jetons lus au plus par le grand modèle


def empreintes_moissons(textes):
    """Ce dont dépend le vecteur d'un texte, en 16 octets : le modèle, son préfixe, son regroupement, la longueur lue et le texte."""
    import hashlib
    import numpy as np
    debut = hashlib.md5('\0'.join([REGLAGES['modele'], REGLAGES.get('modele_prefixe', ''), REGLAGES.get('modele_regroupement', 'tete'), str(LONGUEUR_MOISSON), '']).encode('utf-8'))
    sortie = np.zeros(len(textes), dtype='S16')
    for i, x in enumerate(textes):
        h = debut.copy()
        h.update(x.encode('utf-8', 'surrogatepass'))
        sortie[i] = h.digest()
    return sortie


def vecteurs_lus(cache=None):
    """[(fichier de vecteurs, empreintes de ses lignes)]. Un fichier de vecteurs sans empreintes n'est pas utilisable : on ne sait pas de quels textes il vient."""
    import numpy as np
    lus = []
    for f in sorted(glob.glob(os.path.join(cache or CACHE, 'moissons_vecteurs', '*.empreintes.npy'))):
        v, e = f[:-len('.empreintes.npy')] + '.npy', np.load(f)
        if os.path.exists(v) and len(np.load(v, mmap_mode='r')) == len(e):
            lus.append((v, e))
    return lus


class Modele:
    """Modèle de langue multilingue : transforme des textes en vecteurs de sens (norme 1)."""

    def __init__(self, nom=None):
        import torch
        from transformers import AutoModel, AutoTokenizer
        self.torch = torch
        nom = nom or REGLAGES['modele']
        self.appareil = 'cuda' if torch.cuda.is_available() else 'cpu'
        note('chargement du modèle', nom, 'sur', self.appareil)
        self.tok = AutoTokenizer.from_pretrained(nom)
        # use_safetensors : seul format de poids accepté (l'autre format est refusé par la bibliothèque, à raison)
        self.mod = AutoModel.from_pretrained(nom, dtype=torch.float16 if self.appareil == 'cuda' else torch.float32, use_safetensors=True)
        self.mod = self.mod.to(self.appareil).eval()
        self.dim = self.mod.config.hidden_size
        self.prefixe = REGLAGES.get('modele_prefixe', '')
        self.moyenne = REGLAGES.get('modele_regroupement', 'tete') == 'moyenne'

    def plonger(self, textes, lot=128, longueur=384, bavard=True):
        """Rend un tableau numpy (float16) de forme (nombre de textes, dimension)."""
        import numpy as np
        torch = self.torch
        textes = [self.prefixe + (x or '') for x in textes]
        sortie = np.zeros((len(textes), self.dim), dtype=np.float16)
        ordre = np.argsort([-len(x) for x in textes])          # les plus longs d'abord : lots homogènes
        t0 = time.time()
        with torch.inference_mode():
            for a in range(0, len(textes), lot):
                idx = ordre[a:a + lot]
                entree = self.tok([textes[i] for i in idx], padding=True, truncation=True, max_length=longueur, return_tensors='pt').to(self.appareil)
                etats = self.mod(**entree).last_hidden_state.float()
                if self.moyenne:                               # moyenne des jetons réels (hors remplissage)
                    masque = entree['attention_mask'].unsqueeze(-1).float()
                    v = (etats * masque).sum(1) / masque.sum(1).clamp(min=1.0)
                else:                                          # jeton de tête
                    v = etats[:, 0]
                v = torch.nn.functional.normalize(v, dim=-1)
                sortie[idx] = v.half().cpu().numpy()
                if bavard and (a // lot) % 100 == 0 and a:
                    fait = a + lot
                    note('  vecteurs : %d / %d (%.0f par seconde)' % (min(fait, len(textes)), len(textes), fait / (time.time() - t0)))
        return sortie


# ---------------------------------------------------------------- cellules de la carte (pour charger par morceaux à l'affichage)
# L'espace est découpé en cellules : la DIRECTION par les 6 faces d'un cube, chacune en N_FACE x N_FACE cases,
# la DISTANCE en N_COUCHES tranches égales. Numéro = ((face * N_FACE + iu) * N_FACE + iv) * N_COUCHES + tranche.
# La même formule est écrite en JavaScript dans cosmos/couches.js : les deux doivent rester identiques.
N_FACE = 32
N_COUCHES = 16


def cellules(D, d):
    """D : directions (n, 3) de norme 1 ; d : distances (n) entre 0 et 1. Rend le numéro de cellule de chaque élément."""
    import numpy as np
    A = np.abs(D)
    axe = A.argmax(1)
    lignes = np.arange(len(D))
    majeur = D[lignes, axe]
    face = axe * 2 + (majeur < 0)
    autres = np.array([[1, 2], [0, 2], [0, 1]])[axe]
    m = np.maximum(A[lignes, axe], 1e-9)
    u = np.arctan(D[lignes, autres[:, 0]] / m) * (4 / np.pi)       # entre -1 et 1, cases de taille presque égale
    v = np.arctan(D[lignes, autres[:, 1]] / m) * (4 / np.pi)
    iu = np.clip(((u + 1) * 0.5 * N_FACE).astype(np.int64), 0, N_FACE - 1)
    iv = np.clip(((v + 1) * 0.5 * N_FACE).astype(np.int64), 0, N_FACE - 1)
    tranche = np.clip((np.asarray(d) * N_COUCHES).astype(np.int64), 0, N_COUCHES - 1)
    return (((face * N_FACE + iu) * N_FACE + iv) * N_COUCHES + tranche).astype(np.uint32)

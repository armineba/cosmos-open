# -*- coding: utf-8 -*-
"""Les liens RÉELS : ce que les publications ont effectivement relié. Réponses en JSON, une ligne, pour des agents.

POURQUOI
  Le moteur (moteur.py) relie par RESSEMBLANCE DE SENS (codes courts) : il dépend de notre modèle. Ici, un lien est
  un fait : deux thèmes OpenAlex, deux mots-clés, ou un mot-clé et un thème portés par LA MÊME publication gardée
  (gardes_ids.npy, sans doublons). Le lien est daté par l'année de la publication. « Lien absent » = jamais (ou une
  seule fois) porté ensemble, alors que beaucoup d'intermédiaires relient les deux bouts (A–B fait, B–C fait, A–C
  absent : la découverte par la littérature de Swanson). Les thèmes et mots-clés sont posés par les classeurs
  automatiques d'OpenAlex sur le titre et le résumé : un lien réel dit « ces deux notions sont dans un même texte »,
  pas « un auteur a revendiqué ce lien ».

MÉTHODE (tout en tableaux d'entiers, mémoire bornée, chaque étape reprenable)
  1. proprietaires : un numéro OpenAlex peut figurer dans plusieurs fichiers (mises à jour de l'instantané) ; chaque
     publication gardée est comptée une seule fois, dans le DERNIER fichier qui la contient (proprio.npy).
  2. vocabulaire : mots-clés normalisés (minuscules, espaces réduits et rognés), comptés en publications par fichier,
     fusionnés par DuckDB (mots.parquet : tout le vocabulaire). Seuil : un mot-clé devient un nœud du graphe s'il
     porte au moins SEUIL publications (choisi par la mesure, écrit dans vocabulaire.json et le journal).
  3. index : chaque publication gardée reçoit une « place » (ordre fichier par fichier) ; pour chaque place, la liste
     triée de ses nœuds (thèmes puis mots-clés) ; et par fichier les couples (nœud, place) triés.
  4. postings : pour chaque nœud, ses places (index inversé, post.npy, places croissantes) ; effectifs par année ;
     puis « tranches » : la liste des nœuds de chaque place, coupée en S tranches de nœuds (fichiers tranche_j).
  5. graphe : pour chaque bloc de nœuds A et chaque tranche j, on parcourt les places de A, on y lit les nœuds B de
     la tranche j, et on compte les couples (A, B, année) par tri d'entiers 64 bits. Le lien A–B garde : n (publications),
     première année, et les comptes cumulés jusqu'à fin 2015, 2018, 2021 (pour figer le passé). On ne garde que n ≥ 2
     (un lien porté par une seule publication reste retrouvable exactement par l'index inversé, voir « lien »).
  6. assemblage : graphe symétrique en lignes compressées (CSR) sur disque, lu par morceaux ; « squelette » : pour
     chaque nœud, ses K voisins les plus significatifs selon G = n·ln(n/attendu) (attendu = nA·nB/N : le hasard),
     pour le graphe complet et figé à 2015, 2018, 2021 ; thème dominant de chaque mot-clé (son domaine).

FICHIERS (brut/_cosmos/liens_reels/)
  noeuds.parquet   un nœud par ligne, dans l'ordre des numéros : cle (T10725 thème, K123 mot-clé), type, nom, n,
                   an1 (première année), n2015/n2018/n2021 (cumulés), deg (liens n ≥ 2), domaine, champ, sous_champ
                   (le thème dominant pour un mot-clé), theme_dominant
  noeuds_annees.parquet   (noeud, annee, n) : effectif de chaque nœud par année
  themes_paires_annees.parquet  (a, b, annee, n) : chaque paire de thèmes (a < b, numéros de nœuds) par année
  graphe/ptr.npy, voisin.npy, n.npy, an1.npy (année − 1900, 127 = inconnue), c2015.npy, c2018.npy, c2021.npy
  graphe/sq_tout.npy, sq_2015.npy… (nœuds × K, voisins du squelette, 2^32−1 = vide), sq_tout_n.npy (leurs n)
  post_ptr.npy, post.npy  index inversé nœud → places ; places_gidx.npy (rang dans gardes_ids), places_annee.npy,
                   places_cites.npy, fichiers.json (fichier d'origine de chaque bloc de places)
  liens_reels.log  journal : temps, volumes, seuils, épreuve du passé ; epreuve.json : ses chiffres
  travail/         fichiers intermédiaires. index/, voc/, graphe/, tt/, annees/ sont vidés une fois consommés ;
                   tranche_* (≈ 21 Go) ne servent qu'à refaire l'étape graphe. « construire » saute une étape dont le
                   résultat existe (postings.json « fait », noeuds.parquet) : pour TOUT refaire, vider liens_reels/.
  Années : 1900 dans les tables (et « ≤1900 » dans les réponses) = 1900 ou avant, souvent une date par défaut
  douteuse ; 0 dans les tables = année inconnue (3,5 % des publications).

COMMANDES (depuis le dossier du projet, avec PYTHONIOENCODING=utf-8 : python cosmos/liens_reels.py …)
  construire [--seuil S] [--fils 6]   toutes les étapes dans l'ordre ; reprend là où elle s'était arrêtée
  (étapes seules : proprietaires, vocabulaire, index, postings, graphe, assemblage)
  epreuve [--annees 2015 2018] [--sources 300]   l'épreuve du passé (ancienne définition, epreuve.json)
  epreuve_exacte [--annees 2015 2018] [--sources 300]   la même à comptes exacts (absent = 0 publication commune
            datée ≤ Y ; publications sans année ignorées) ; epreuve_exacte.json ; reprend
            Groupes de sources des deux épreuves exactes : « hasard », « coeur » (cœur énergie-finance, noeuds_coeur : 1 %
            de hors-sujet à la lecture) et « energie_finance » (l'ancien groupe large, 43 % de hors-sujet, gardé pour comparer)
  trouver "texte" [--k 10]            retrouver un thème ou un mot-clé (recherche tolérante)
  lien A B                            A et B sont-ils reliés ? depuis quand, combien, par année, exemples
  voisins X [--k 20] [--type mot|theme|tout] [--n-min 3]
  absents X [--k 20] [--type …] [--taille-min 50] [--taille-max N] [--domaine …] [--champ …] [--loin]
            [--fige 2015|2018|2021] [--score aa|ra|cn] [--max-liens 0] [--attendu-min x] [--variantes] [--absence-graphe]
            (comptes EXACTS depuis le 21/12/2026 : n_avec_x = publications communes (≤ Y si figé) ; seuls les C à
             n_avec_x ≤ max-liens, 0 par défaut, sont rendus ; --absence-graphe : ancien comportement, absent du graphe
             à n ≥ 2 où 0 voulait dire « 0 ou 1 »)
            (score par défaut aa = Adamic-Adar, le meilleur à l'épreuve du passé ; --loin : autre champ que X ;
             les variantes d'écriture / spécialisations de X sont écartées sauf --variantes)
  chaine X Y [--n-min 3]              la chaîne de liens réels la plus solide de X à Y
  etat                                volumes et réglages
  CITATIONS (brut/openalex/citations/, ajout du 21/12/2026 ; fichiers décrits en tête de la partie « citations ») :
  citations [--fils 6]                construit tout (cite, citée par, flux par année) ; reprend
  flux A [B] [--k 20]                 A lit B / B lit A par année citante (avec B) ; sinon ce que A lit et qui lit A
  cite W… [--k 20] / citee W… [--k 20]   ce que cite W / qui cite W (les plus citées d'abord, avec titres)
  absents_cit X [--absence forte|faux] [mêmes options que absents]   absents + citations entre X et C :
            absence forte = aucune publication commune ni citation ; faux absent = aucune publication commune
            mais des citations ; presque absent = une seule publication commune
  epreuve_cit [--annees 2015 2018] [--sources 300] [--ancienne-definition]   l'épreuve du passé avec citations,
            comptes exacts (epreuve_citations_exacte.json ; ancienne définition : epreuve_citations.json) ; mêmes sources
            qu'epreuve_exacte ; reprend (une ligne par source dans …_sources.jsonl) ; tout est lu en série, une fois par année
  mesurer_flux_mots                   mesure la taille qu'aurait un flux mot-clé → mot-clé
  X, A, B : « T10725 », « K123 », ou un nom (thème ou mot-clé) ; le nom compris est rendu dans la réponse.
"""
import argparse
import collections
import glob
import json
import math
import os
import sys
import time

try:
    import numpy as np
except ModuleNotFoundError as e:
    if __name__ != '__main__':
        raise
    import portable
    portable.bibliotheque_absente(e)

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from outils import CACHE, RACINE, en_pause, fichier_de_pause  # noqa: E402

# Ce fichier ne change PAS le dossier courant : importer un module ne doit rien changer chez qui l'importe
# (l'entraînement de nuit le recharge à chaque passe). Tous les chemins sont entiers, construits sur RACINE.
ESSAI = int(os.environ.get('LIENS_REELS_ESSAI', '0') or 0)   # > 0 : essai sur ce nombre de fichiers, dans liens_reels_essai/
SORTIE = os.path.join(CACHE, 'liens_reels_essai' if ESSAI else 'liens_reels')
TRAVAIL = os.path.join(SORTIE, 'travail')
GRAPHE = os.path.join(SORTIE, 'graphe')
JOURNAL = os.path.join(SORTIE, 'liens_reels.log')
GARDES = os.path.join(CACHE, 'gardes_ids.npy')
FRAIS = os.path.join(CACHE, 'frais.parquet')
FILS = 6
MEMOIRE_DUCK = '6GB'
COUPURES = (2015, 2018, 2021)              # graphes figés : comptes cumulés jusqu'à la fin de ces années
AN0, AN_INCONNU = 1900, 127                # année codée sur 7 bits : annee - 1900 (0 = avant 1901), 127 = inconnue
K_SQ = 100                                 # voisins gardés par nœud dans le squelette
TRANCHES = 8                               # S : tranches de nœuds pour le calcul du graphe
BUDGET = 16_000_000                        # couples dépliés au plus par morceau de calcul (≈ 0,8 Go par fil)
PLACES_PAR_BLOC = 8_000_000                # places parcourues au plus par bloc de nœuds (étape graphe)
VIDE = np.uint32(0xFFFFFFFF)
BALAYAGE = 20_000                          # carte réduite : candidats comptés exactement au plus par « absents » (la réponse dit si on s'arrête là)
FILS_LECTURE = 32                          # comptes exacts : lectures de places en vol à la fois (le disque est le goulot, pas le
                                           # processeur ; mesuré le 22/12/2026 : 4,3 fois plus vite à 32, 3,1 à 16) ; 1 = comme avant
PAS_LECTURE = 2_000                        # places confiées d'un coup à un fil de lecture
PAQUET_LECTURE = 1_000_000                 # valeurs reçues avant de compter (un bincount coûte un tableau de NN cases)
DRAPEAU_JEU = fichier_de_pause()           # tant qu'il existe : aucune lecture lourde ; '' sur une machine qui n'en a pas



# ---------------------------------------------------------------- petits outils
def prevoir(*dossiers):
    """Crée ces dossiers s'ils manquent. L'import, lui, n'en crée aucun : c'est la première ÉCRITURE qui les crée, pour
    qu'un clone neuf, un import ou un essai laissent brut/ intact tant qu'on ne fait que lire."""
    for dossier in dossiers:
        if dossier:
            os.makedirs(dossier, exist_ok=True)


def journal(*a):
    ligne = time.strftime('[%Y-%m-%d %H:%M:%S] ') + ' '.join(str(x) for x in a)
    print(ligne, flush=True)
    prevoir(os.path.dirname(JOURNAL))                  # le journal peut être le tout premier écrit
    with open(JOURNAL, 'a', encoding='utf-8') as f:
        f.write(ligne + '\n')


def remplacer(tmp, cible):
    """os.replace qui réessaie : sous Windows, un lecteur ouvert sur la cible le fait échouer un moment."""
    for essai in range(60):
        try:
            os.replace(tmp, cible)
            return
        except PermissionError:
            time.sleep(1 + essai)
    os.replace(tmp, cible)


def borner_memoire(mo=2500):
    """Plafonne la mémoire vive occupée par ce processus (Windows). Les gros tableaux sont mappés : les pages lues restent
    comptées au processus tant que rien ne les réclame (7 Go vus pour 0,4 Go de vraie mémoire), et la machine paraît
    pleine. Avec un plafond ferme, les pages en trop retournent au cache du système : rien n'est perdu. Rend vrai si posé."""
    if os.name != 'nt':
        return False
    import ctypes
    k = ctypes.WinDLL('kernel32', use_last_error=True)
    k.GetCurrentProcess.restype = ctypes.c_void_p
    k.SetProcessWorkingSetSizeEx.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_size_t, ctypes.c_uint32]
    return bool(k.SetProcessWorkingSetSizeEx(k.GetCurrentProcess(), 100 << 20, int(mo) << 20, 0x2 | 0x4))   # minimum souple, maximum ferme


def ecrire_json(chemin, obj):
    prevoir(os.path.dirname(chemin))
    tmp = '%s.%d.tmp' % (chemin, os.getpid())
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
    remplacer(tmp, chemin)


def lire_json(chemin, defaut=None):
    if os.path.exists(chemin):
        with open(chemin, encoding='utf-8') as f:
            return json.load(f)
    return defaut


def sauver_npy(chemin, tableau):
    prevoir(os.path.dirname(chemin))
    with open(chemin + '.tmp', 'wb') as f:
        np.save(f, tableau)
    remplacer(chemin + '.tmp', chemin)


def duck(dossier=None):
    import duckdb
    tmp = os.path.join(dossier or SORTIE, '_duck_tmp')
    os.makedirs(tmp, exist_ok=True)
    con = duckdb.connect()
    con.sql(f"SET threads={FILS}; SET memory_limit='{MEMOIRE_DUCK}'; SET temp_directory='{tmp.replace(chr(92), '/')}'")
    return con


def fichiers_sources():
    f = sorted(glob.glob(os.path.join(RACINE, 'brut', 'openalex', 'works', '*.parquet'))) + ([FRAIS] if os.path.exists(FRAIS) else [])
    if ESSAI:
        f = f[::max(1, len(f) // ESSAI)][:ESSAI]
    return [x.replace('\\', '/') for x in f]


def _chemin_source(x):
    """Un fichiers.json écrit avant le 23/12/2026 garde des chemins RELATIFS à la racine du dépôt : le module changeait
    alors de dossier à son import. Il ne le fait plus, donc un chemin relatif se résout sur RACINE, jamais sur le dossier
    courant — sinon « lien » dirait « titres indisponibles » alors que les fichiers sont là, selon l'endroit d'où on
    lance la commande. Rien à réécrire sur le disque."""
    return x if os.path.isabs(x) else os.path.join(RACINE, x)


def code_annee(a):
    """Tableau d'années (0 = absente) → code sur 7 bits."""
    a = np.asarray(a, dtype=np.int64)
    c = np.clip(a - AN0, 0, 126)
    return np.where((a <= 0) | (a > 2026), AN_INCONNU, c).astype(np.uint8)


def bassin(fonction, taches, rappel, init=None, initargs=(), fils=None):
    """Distribue les tâches sur des processus ; rappel(résultat) est appelé dans l'ordre de soumission."""
    import concurrent.futures
    fils = fils or FILS
    taches = iter(taches)
    with concurrent.futures.ProcessPoolExecutor(fils, initializer=init, initargs=initargs) as ex:
        attente = collections.deque()

        def remplir():
            while len(attente) < fils + 2:
                t = next(taches, None)
                if t is None:
                    return
                attente.append(ex.submit(fonction, t))
        remplir()
        while attente:
            r = attente.popleft().result()
            remplir()
            rappel(r)


ETAT = {}                                    # état des processus de calcul (rempli par leur initialisation)


def _ids_gardes(t):
    """Colonne id 'W123' → position dans gardes_ids et masque « gardée »."""
    import pyarrow as pa
    import pyarrow.compute as pc
    ids = pc.cast(pc.utf8_slice_codeunits(t.column('id'), 1), pa.int64()).to_numpy()
    g = ETAT['gardes']
    o = np.argsort(ids, kind='stable')              # cherchés dans l'ordre : bien plus rapide sur un fichier mappé froid
    pos = np.empty(len(ids), dtype=np.int64)
    pos[o] = np.minimum(np.searchsorted(g, ids[o]), len(g) - 1)
    return pos, g[pos] == ids


def _normaliser(mots):
    import pyarrow.compute as pc
    v = pc.replace_substring_regex(pc.list_flatten(mots), pattern=r'\s+', replacement=' ')
    return pc.utf8_lower(pc.utf8_trim_whitespace(v)), pc.list_parent_indices(mots).to_numpy()


def _lignes_possedees(t, k):
    """Lignes du fichier k comptées ici : gardées, possédées par ce fichier, un numéro une seule fois."""
    pos, ok = _ids_gardes(t)
    ok &= ETAT['proprio'][pos] == k + 1
    lignes = np.nonzero(ok)[0]
    _, premier = np.unique(pos[lignes], return_index=True)
    lignes = np.sort(lignes[premier])
    return lignes, pos[lignes]


# ---------------------------------------------------------------- étape 1 : propriétaires
def _init_gardes():
    ETAT['gardes'] = np.load(GARDES, mmap_mode='r')


def _proprio_fichier(tache):
    import pyarrow.parquet as pq
    k, f = tache
    t = pq.read_table(f, columns=['id'])
    pos, ok = _ids_gardes(t)
    return k, np.unique(pos[ok]).astype(np.uint32), t.num_rows


def proprietaires():
    fichiers = fichiers_sources()
    prevoir(SORTIE, TRAVAIL)
    chemin, suivi = os.path.join(SORTIE, 'proprio.npy'), os.path.join(TRAVAIL, 'proprietaires.json')
    if lire_json(os.path.join(SORTIE, 'fichiers.json')):
        journal('proprietaires : déjà fait')
        return
    G = len(np.load(GARDES, mmap_mode='r'))
    etat = lire_json(suivi, {'fait': [], 'lues': 0, 'deja_vues': 0})
    proprio = np.lib.format.open_memmap(chemin, mode='r+' if os.path.exists(chemin) else 'w+', dtype=np.uint16, shape=(G,))
    fait = set(etat['fait'])
    taches = [(k, f) for k, f in enumerate(fichiers) if k not in fait]
    journal('proprietaires : %d fichiers à lire sur %d, %d publications gardées' % (len(taches), len(fichiers), G))
    t0, compte = time.time(), [0]

    def rappel(r):
        k, pos, lues = r
        anc = proprio[pos]
        etat['deja_vues'] += int((anc != 0).sum())
        proprio[pos] = np.maximum(anc, k + 1)
        etat['lues'] += lues
        etat['fait'].append(k)
        compte[0] += 1
        if compte[0] % 50 == 0 or compte[0] == len(taches):
            proprio.flush()
            ecrire_json(suivi, etat)
            journal('  %d / %d fichiers, %.0f s' % (compte[0], len(taches), time.time() - t0))
    bassin(_proprio_fichier, taches, rappel, init=_init_gardes)
    proprio.flush()
    ecrire_json(suivi, etat)
    comptes = np.bincount(proprio, minlength=len(fichiers) + 1)
    places = comptes[1:].astype(np.int64)
    bases = np.concatenate([[0], np.cumsum(places)]).tolist()
    ecrire_json(os.path.join(SORTIE, 'fichiers.json'), {'fichiers': fichiers, 'places': places.tolist(), 'bases': bases,
                                                        'orphelines': int(comptes[0]), 'lues': etat['lues'],
                                                        'presentes_plusieurs_fois': etat['deja_vues']})
    journal('proprietaires : %d enregistrements lus ; %d publications gardées placées ; %d gardées introuvables ; '
            '%d rencontres d\'un numéro déjà vu dans un autre fichier (comptées une fois) ; %.0f s'
            % (etat['lues'], bases[-1], comptes[0], etat['deja_vues'], time.time() - t0))


# ---------------------------------------------------------------- étape 2 : vocabulaire
def _init_proprio():
    _init_gardes()
    ETAT['proprio'] = np.load(os.path.join(SORTIE, 'proprio.npy'), mmap_mode='r')


def _vocab_fichier(tache):
    import pyarrow as pa
    import pyarrow.compute as pc
    import pyarrow.parquet as pq
    k, f, sortie = tache
    t = pq.read_table(f, columns=['id', 'mots'])
    lignes, _ = _lignes_possedees(t, k)
    mots = t.column('mots').take(pa.array(lignes)).combine_chunks()
    norm, parent = _normaliser(mots)
    tab = pa.table({'p': pa.array(parent), 'm': norm}).filter(pc.greater(pc.utf8_length(norm), 0))
    tab = tab.group_by(['p', 'm']).aggregate([])                       # un mot une fois par publication
    tab = tab.group_by('m').aggregate([('p', 'count')]).rename_columns(['mot', 'n'])
    pq.write_table(tab, sortie + '.tmp', compression='zstd')
    remplacer(sortie + '.tmp', sortie)
    return k, len(lignes), len(norm)


def vocabulaire(seuil=None):
    import pyarrow.parquet as pq
    prevoir(SORTIE)
    info = lire_json(os.path.join(SORTIE, 'fichiers.json'))
    dossier = os.path.join(TRAVAIL, 'voc')
    os.makedirs(dossier, exist_ok=True)
    f_vocab = os.path.join(SORTIE, 'vocabulaire.json')
    if lire_json(f_vocab):
        journal('vocabulaire : déjà fait (seuil %d)' % lire_json(f_vocab)['seuil'])
        return
    taches = [(k, f, os.path.join(dossier, '%04d.parquet' % k)) for k, f in enumerate(map(_chemin_source, info['fichiers']))
              if not os.path.exists(os.path.join(dossier, '%04d.parquet' % k))]
    journal('vocabulaire : %d fichiers à lire' % len(taches))
    t0, compte = time.time(), [0, 0, 0]

    def rappel(r):
        k, m, occ = r
        if m != info['places'][k]:
            raise RuntimeError('fichier %d : %d lignes possédées, %d attendues' % (k, m, info['places'][k]))
        compte[0] += 1
        compte[1] += m
        compte[2] += occ
        if compte[0] % 100 == 0:
            journal('  %d / %d fichiers, %d publications, %d mots-clés lus, %.0f s' % (compte[0], len(taches), compte[1], compte[2], time.time() - t0))
    bassin(_vocab_fichier, taches, rappel, init=_init_proprio)
    f_mots = os.path.join(SORTIE, 'mots.parquet')
    if not os.path.exists(f_mots):
        journal('vocabulaire : fusion par DuckDB')
        con = duck()
        d = dossier.replace('\\', '/')
        con.sql(f"COPY (SELECT mot, sum(n)::BIGINT AS n FROM read_parquet('{d}/*.parquet') GROUP BY mot ORDER BY n DESC, mot) "
                f"TO '{(f_mots + '.tmp').replace(chr(92), '/')}' (FORMAT parquet, COMPRESSION zstd)")
        con.close()
        remplacer(f_mots + '.tmp', f_mots)
    n = pq.read_table(f_mots, columns=['n']).column('n').to_numpy()
    total = n.sum()
    lignes = []
    for s in (1, 2, 3, 5, 10, 20, 50, 100, 1000):
        k = n >= s
        lignes.append({'seuil': s, 'mots': int(k.sum()), 'part_des_occurrences': round(float(n[k].sum() / total), 4)})
        journal('  seuil %5d publications : %9d mots-clés, %.1f %% des occurrences' % (s, k.sum(), 100 * n[k].sum() / total))
    if seuil is None:
        journal('vocabulaire : mesures faites ; relancer avec --seuil S pour fixer le seuil')
        return
    con = duck()
    f_voc = os.path.join(SORTIE, 'vocabulaire.parquet')
    con.sql(f"COPY (SELECT mot, n FROM read_parquet('{f_mots.replace(chr(92), '/')}') WHERE n >= {int(seuil)} ORDER BY mot) "
            f"TO '{(f_voc + '.tmp').replace(chr(92), '/')}' (FORMAT parquet, COMPRESSION zstd)")
    con.close()
    remplacer(f_voc + '.tmp', f_voc)
    nv = pq.read_metadata(f_voc).num_rows
    ecrire_json(f_vocab, {'seuil': int(seuil), 'mots_gardes': nv, 'mots_distincts': int(len(n)), 'occurrences': int(total),
                          'mesures': lignes, 'temps_s': round(time.time() - t0)})
    journal('vocabulaire : seuil %d publications → %d mots-clés gardés sur %d distincts (%.1f %% des occurrences)'
            % (seuil, nv, len(n), 100 * n[n >= seuil].sum() / total))


def themes_liste():
    """Thèmes OpenAlex triés par numéro : liste de (cle, infos). Mis en cache dans themes.json."""
    f = os.path.join(SORTIE, 'themes.json')
    t = lire_json(f)
    if t is None:
        from outils import lire_themes
        brut = lire_themes()
        t = [[k, {c: v[c] for c in ('nom', 'sous_champ', 'champ', 'domaine')}] for k, v in sorted(brut.items(), key=lambda x: int(x[0][1:]))]
        ecrire_json(f, t)
    return t


# ---------------------------------------------------------------- étape 3 : index
def _init_index():
    import pyarrow.parquet as pq
    _init_proprio()
    themes = themes_liste()
    carte = np.full(100000, -1, dtype=np.int64)
    for i, (cle, _) in enumerate(themes):
        carte[int(cle[1:])] = i
    ETAT['carte_themes'] = carte
    ETAT['NT'] = len(themes)
    ETAT['vocab'] = pq.read_table(os.path.join(SORTIE, 'vocabulaire.parquet'), columns=['mot']).column('mot').combine_chunks()
    ETAT['info'] = lire_json(os.path.join(SORTIE, 'fichiers.json'))


def _index_fichier(tache):
    import pyarrow as pa
    import pyarrow.compute as pc
    import pyarrow.parquet as pq
    k, prefixe = tache
    info, NT = ETAT['info'], ETAT['NT']
    t = pq.read_table(_chemin_source(info['fichiers'][k]), columns=['id', 'annee', 'cites', 'sujets', 'mots'])
    lignes, gidx = _lignes_possedees(t, k)
    m = len(lignes)
    t = t.take(pa.array(lignes))
    base = info['bases'][k]
    # thèmes
    s = t.column('sujets').combine_chunks()
    par_t = pc.list_parent_indices(s).to_numpy()
    num = pc.cast(pc.utf8_slice_codeunits(pc.list_flatten(s), 1), pa.int64(), safe=False).fill_null(0).to_numpy()
    nd_t = ETAT['carte_themes'][np.clip(num, 0, 99999)]
    ok = nd_t >= 0
    par_t, nd_t = par_t[ok], nd_t[ok]
    # mots-clés
    norm, par_k = _normaliser(t.column('mots').combine_chunks())
    de = pc.dictionary_encode(norm)
    rang = pc.index_in(de.dictionary, value_set=ETAT['vocab']).fill_null(-1).to_numpy().astype(np.int64)
    nd_k = rang[de.indices.to_numpy()]
    ok = nd_k >= 0
    par_k, nd_k = par_k[ok], nd_k[ok] + NT
    # liste triée des nœuds de chaque place
    cle = np.unique((np.concatenate([par_t, par_k]).astype(np.uint64) << np.uint64(32)) | np.concatenate([nd_t, nd_k]).astype(np.uint64))
    place = (cle >> np.uint64(32)).astype(np.int64)
    noeud = (cle & np.uint64(0xFFFFFFFF)).astype(np.uint32)
    lon = np.bincount(place, minlength=m)
    if lon.max(initial=0) > 255:
        raise RuntimeError('fichier %d : plus de 255 nœuds pour une publication' % k)
    ordre = np.argsort(noeud, kind='stable')
    annee = code_annee(t.column('annee').fill_null(0).to_numpy())
    cites = t.column('cites').fill_null(0).to_numpy().astype(np.uint32)
    for nom, tab in (('lon', lon.astype(np.uint8)), ('fwd', noeud), ('pn', noeud[ordre]),
                     ('ps', (base + place[ordre]).astype(np.uint32)), ('g', gidx.astype(np.uint32)),
                     ('an', annee), ('ci', cites)):
        sauver_npy('%s_%s.npy' % (prefixe, nom), tab)
    with open(prefixe + '.ok', 'w') as f:
        f.write('%d %d\n' % (m, len(noeud)))
    return k, m, len(noeud), len(nd_t), len(nd_k)


def index():
    info = lire_json(os.path.join(SORTIE, 'fichiers.json'))
    dossier = os.path.join(TRAVAIL, 'index')
    os.makedirs(dossier, exist_ok=True)
    themes_liste()                                  # écrit themes.json avant que les processus le lisent
    taches = [(k, os.path.join(dossier, '%04d' % k)) for k in range(len(info['fichiers']))
              if not os.path.exists(os.path.join(dossier, '%04d.ok' % k))]
    journal('index : %d fichiers à lire' % len(taches))
    t0, c = time.time(), [0, 0, 0, 0, 0]

    def rappel(r):
        k, m, e, et, ek = r
        if m != info['places'][k]:
            raise RuntimeError('fichier %d : %d places, %d attendues' % (k, m, info['places'][k]))
        c[0] += 1
        c[1] += m
        c[2] += e
        c[3] += et
        c[4] += ek
        if c[0] % 100 == 0 or c[0] == len(taches):
            journal('  %d / %d fichiers, %d publications, %d liens publication–nœud (%d thèmes, %d mots-clés lus), %.0f s'
                    % (c[0], len(taches), c[1], c[2], c[3], c[4], time.time() - t0))
    bassin(_index_fichier, taches, rappel, init=_init_index)
    journal('index : fait en %.0f s' % (time.time() - t0))


# ---------------------------------------------------------------- étape 4 : index inversé, comptes, tranches
def _noeuds_compte():
    themes = themes_liste()
    import pyarrow.parquet as pq
    return len(themes), len(themes) + pq.read_metadata(os.path.join(SORTIE, 'vocabulaire.parquet')).num_rows


def postings():
    info = lire_json(os.path.join(SORTIE, 'fichiers.json'))
    prevoir(SORTIE, TRAVAIL)
    K = len(info['fichiers'])
    NT, NN = _noeuds_compte()
    Gs = info['bases'][-1]
    pre = [os.path.join(TRAVAIL, 'index', '%04d' % k) for k in range(K)]
    if not all(os.path.exists(p + '.ok') for p in pre):
        raise RuntimeError('index incomplet : relancer « index »')
    t0 = time.time()
    suivi = os.path.join(TRAVAIL, 'postings.json')
    etat = lire_json(suivi, {})
    # 4a. attributs des places, mis bout à bout
    for nom, fic, dt in (('g', 'places_gidx.npy', np.uint32), ('an', 'places_annee.npy', np.uint8), ('ci', 'places_cites.npy', np.uint32)):
        cible = os.path.join(SORTIE, fic)
        if os.path.exists(cible):
            continue
        out = np.lib.format.open_memmap(cible + '.tmp', mode='w+', dtype=dt, shape=(Gs,))
        for k in range(K):
            out[info['bases'][k]:info['bases'][k + 1]] = np.load('%s_%s.npy' % (pre[k], nom))
        out.flush()
        del out
        remplacer(cible + '.tmp', cible)
    journal('postings : attributs des places écrits (%d places), %.0f s' % (Gs, time.time() - t0))
    annee_place = np.load(os.path.join(SORTIE, 'places_annee.npy'), mmap_mode='r')
    # 4b. effectif de chaque nœud
    f_cpt = os.path.join(TRAVAIL, 'comptes_noeuds.npy')
    if not os.path.exists(f_cpt):
        cpt = np.zeros(NN, dtype=np.int64)
        for k in range(K):
            cpt += np.bincount(np.load('%s_pn.npy' % pre[k]), minlength=NN)
        sauver_npy(f_cpt, cpt)
    cpt = np.load(f_cpt)
    E = int(cpt.sum())
    ptr = np.concatenate([[0], np.cumsum(cpt)]).astype(np.int64)
    if not os.path.exists(os.path.join(SORTIE, 'post_ptr.npy')):
        sauver_npy(os.path.join(SORTIE, 'post_ptr.npy'), ptr)
    journal('postings : %d nœuds (%d thèmes), %d liens publication–nœud' % (NN, NT, E))
    # 4c. index inversé par parts de nœuds
    parts, a = [], 0
    while a < NN:
        b = a + 1
        while b < NN and ptr[b + 1] - ptr[a] <= 100_000_000 and b - a < 200_000:
            b += 1
        parts.append((a, b))
        a = b
    f_post = os.path.join(SORTIE, 'post.npy')
    post = np.lib.format.open_memmap(f_post, mode='r+' if os.path.exists(f_post) else 'w+', dtype=np.uint32, shape=(E,))
    dossier_an = os.path.join(TRAVAIL, 'annees')
    os.makedirs(dossier_an, exist_ok=True)
    for ip, (a, b) in enumerate(parts):
        f_an = os.path.join(dossier_an, '%04d.npz' % ip)
        if os.path.exists(f_an):
            continue
        buf = np.empty(ptr[b] - ptr[a], dtype=np.uint32)
        curseur = (ptr[a:b] - ptr[a]).copy()
        for k in range(K):
            pn = np.load('%s_pn.npy' % pre[k], mmap_mode='r')
            lo, hi = np.searchsorted(pn, [a, b])
            if hi <= lo:
                continue
            nd = np.asarray(pn[lo:hi]).astype(np.int64) - a
            ps = np.load('%s_ps.npy' % pre[k], mmap_mode='r')[lo:hi]
            u, debut, nb = np.unique(nd, return_index=True, return_counts=True)
            pos = np.repeat(curseur[u] - debut, nb) + np.arange(len(nd))
            buf[pos] = ps
            curseur[u] += nb
        post[ptr[a]:ptr[b]] = buf
        post.flush()
        ans = annee_place[buf]
        cle = np.repeat(np.arange(b - a, dtype=np.int64), cpt[a:b]) * 128 + ans
        nb = np.bincount(cle, minlength=(b - a) * 128)
        u = np.nonzero(nb)[0]
        nb = nb[u]
        with open(f_an + '.tmp', 'wb') as f:
            np.savez(f, noeud=(u // 128 + a).astype(np.uint32), annee=(u % 128).astype(np.uint8), n=nb.astype(np.uint32))
        remplacer(f_an + '.tmp', f_an)
        if ip % 10 == 0:
            journal('  part %d / %d de l\'index inversé (nœuds %d à %d), %.0f s' % (ip + 1, len(parts), a, b, time.time() - t0))
    del post
    # effectifs par nœud et par année
    f_na = os.path.join(SORTIE, 'noeuds_annees.parquet')
    if not (os.path.exists(f_na) and os.path.exists(os.path.join(SORTIE, 'noeuds_comptes.npz'))):   # coupure entre les deux : refaire
        import pyarrow as pa
        import pyarrow.parquet as pq
        morceaux = [np.load(os.path.join(dossier_an, '%04d.npz' % ip)) for ip in range(len(parts))]
        nd = np.concatenate([x['noeud'] for x in morceaux])
        an = np.concatenate([x['annee'] for x in morceaux]).astype(np.int16)
        nb = np.concatenate([x['n'] for x in morceaux])
        annee = np.where(an == AN_INCONNU, 0, an + AN0).astype(np.int16)
        if not os.path.exists(f_na):
            pq.write_table(pa.table({'noeud': nd, 'annee': annee, 'n': nb}), f_na + '.tmp', compression='zstd', row_group_size=1_000_000)
            remplacer(f_na + '.tmp', f_na)
        # résumé par nœud : n, première année, cumulés aux coupures ; et N par coupure
        an1 = np.full(NN, AN_INCONNU, dtype=np.uint8)
        np.minimum.at(an1, nd, an.astype(np.uint8))
        res = {'n': cpt, 'an1': an1}
        for Y in COUPURES:
            m = an <= Y - AN0
            res['c%d' % Y] = np.bincount(nd[m], weights=nb[m], minlength=NN).astype(np.int64)
        tot = np.bincount(annee_place, minlength=128)
        res['places_par_code_annee'] = tot
        with open(os.path.join(SORTIE, 'noeuds_comptes.npz.tmp'), 'wb') as f:
            np.savez(f, **res)
        remplacer(os.path.join(SORTIE, 'noeuds_comptes.npz.tmp'), os.path.join(SORTIE, 'noeuds_comptes.npz'))
    journal('postings : index inversé et effectifs par année écrits, %.0f s' % (time.time() - t0))
    # 4d. tranches : la liste des nœuds de chaque place, coupée par plages de nœuds équilibrées
    f_tr = os.path.join(TRAVAIL, 'tranches.json')
    if lire_json(f_tr) is None:
        cible = np.arange(1, TRANCHES) * (E / TRANCHES)
        bornes = [0] + [int(x) for x in np.searchsorted(ptr[1:], cible)] + [NN]
        bornes = sorted(set(bornes))
        S = len(bornes) - 1
        sorties = [open(os.path.join(TRAVAIL, 'tranche_%d.bin.tmp' % j), 'wb') for j in range(S)]
        ptrs = [np.lib.format.open_memmap(os.path.join(TRAVAIL, 'tranche_%d_ptr.npy.tmp' % j), mode='w+', dtype=np.uint32, shape=(Gs + 1,)) for j in range(S)]
        curs = [0] * S
        for k in range(K):
            lon = np.load('%s_lon.npy' % pre[k]).astype(np.int64)
            fwd = np.load('%s_fwd.npy' % pre[k])
            m = len(lon)
            place = np.repeat(np.arange(m), lon)
            tr = np.searchsorted(bornes, fwd, side='right') - 1
            b0 = info['bases'][k]
            for j in range(S):
                sel = tr == j
                lj = np.bincount(place[sel], minlength=m)
                ptrs[j][b0 + 1:b0 + m + 1] = curs[j] + np.cumsum(lj)
                sorties[j].write(fwd[sel].tobytes())
                curs[j] += int(lj.sum())
            if k % 200 == 0:
                journal('  tranches : fichier %d / %d, %.0f s' % (k, K, time.time() - t0))
        for j in range(S):
            sorties[j].close()
            ptrs[j].flush()
        del ptrs
        for j in range(S):
            remplacer(os.path.join(TRAVAIL, 'tranche_%d.bin.tmp' % j), os.path.join(TRAVAIL, 'tranche_%d.bin' % j))
            remplacer(os.path.join(TRAVAIL, 'tranche_%d_ptr.npy.tmp' % j), os.path.join(TRAVAIL, 'tranche_%d_ptr.npy' % j))
        ecrire_json(f_tr, {'bornes': bornes, 'tailles': curs})
        journal('postings : %d tranches de nœuds, tailles %s, %.0f s' % (S, curs, time.time() - t0))
    etat['fait'] = True
    ecrire_json(suivi, etat)


# ---------------------------------------------------------------- étape 5 : graphe
def _init_graphe():
    ETAT['post_ptr'] = np.load(os.path.join(SORTIE, 'post_ptr.npy'), mmap_mode='r')
    ETAT['post'] = np.load(os.path.join(SORTIE, 'post.npy'), mmap_mode='r')
    ETAT['annee'] = np.load(os.path.join(SORTIE, 'places_annee.npy'), mmap_mode='r')
    ETAT['tranches'] = {}
    ETAT['NT'], ETAT['NN'] = _noeuds_compte()


def _tranche(j):
    if j not in ETAT['tranches']:
        ETAT['tranches'][j] = (np.load(os.path.join(TRAVAIL, 'tranche_%d_ptr.npy' % j), mmap_mode='r'),
                               np.memmap(os.path.join(TRAVAIL, 'tranche_%d.bin' % j), dtype=np.uint32, mode='r'))
    return ETAT['tranches'][j]


def _regrouper(cles, nb):
    """Clés triées et uniques par morceau → somme des comptes par clé sur tous les morceaux."""
    if len(cles) == 1:
        return cles[0], nb[0]
    c = np.concatenate(cles)
    n = np.concatenate(nb)
    o = np.argsort(c, kind='stable')
    c, n = c[o], n[o]
    debut = np.concatenate([[0], np.nonzero(c[1:] != c[:-1])[0] + 1])
    return c[debut], np.add.reduceat(n, debut)


def _graphe_bloc(tache):
    j, r0, r1, chemin = tache
    NT, NN = ETAT['NT'], ETAT['NN']
    pp = np.asarray(ETAT['post_ptr'][r0:r1 + 1]).astype(np.int64)
    places = np.asarray(ETAT['post'][pp[0]:pp[-1]]).astype(np.int64)
    ligne = np.repeat(np.arange(r1 - r0, dtype=np.uint32), np.diff(pp))
    tptr, tdon = _tranche(j)
    debut = np.asarray(tptr[places]).astype(np.int64)
    lon = (np.asarray(tptr[places + 1]).astype(np.int64) - debut).astype(np.int32)
    yc = np.asarray(ETAT['annee'][places])
    del places
    bits_b = max(int(NN).bit_length(), 1)
    cum = np.cumsum(lon, dtype=np.int64)
    deplies = int(cum[-1]) if len(cum) else 0
    coupes = [0] + [int(x) for x in np.searchsorted(cum, np.arange(BUDGET, deplies, BUDGET))] + [len(lon)]
    del cum
    cles, nbs = [], []
    for a, b in zip(coupes[:-1], coupes[1:]):
        if b <= a:
            continue
        l = lon[a:b]
        tot = int(l.sum(dtype=np.int64))
        if tot == 0:
            continue
        idx = np.repeat(debut[a:b] - (np.cumsum(l, dtype=np.int64) - l), l) + np.arange(tot, dtype=np.int64)
        voisin = np.asarray(tdon[idx]).astype(np.uint64)
        del idx
        lg = np.repeat(ligne[a:b], l).astype(np.uint64)
        garde = voisin != lg + np.uint64(r0)
        cle = (((lg << np.uint64(bits_b)) | voisin) << np.uint64(7)) | np.repeat(yc[a:b], l).astype(np.uint64)
        del voisin, lg
        u, n = np.unique(cle[garde], return_counts=True)
        del cle, garde
        cles.append(u)
        nbs.append(n.astype(np.uint32))
    if cles:
        cle, n = _regrouper(cles, nbs)
    else:
        cle, n = np.zeros(0, np.uint64), np.zeros(0, np.uint32)
    y = (cle & np.uint64(127)).astype(np.uint8)
    paire = cle >> np.uint64(7)
    r = (paire >> np.uint64(bits_b)).astype(np.int64) + r0
    v = (paire & np.uint64((1 << bits_b) - 1)).astype(np.int64)
    # paires de thèmes par année (a < b)
    tt = (r < NT) & (v < NT) & (r < v)
    sortie = {'tt_a': r[tt].astype(np.uint16), 'tt_b': v[tt].astype(np.uint16), 'tt_an': y[tt], 'tt_n': n[tt]}
    # regroupement par paire
    if len(paire):
        d = np.concatenate([[0], np.nonzero(paire[1:] != paire[:-1])[0] + 1])
    else:
        d = np.zeros(0, np.int64)
    ntot = np.add.reduceat(n.astype(np.int64), d) if len(d) else np.zeros(0, np.int64)
    garde = ntot >= 2
    sortie.update({'r': (r[d][garde] - r0).astype(np.uint32), 'v': v[d][garde].astype(np.uint32),
                   'n': ntot[garde].astype(np.uint32), 'an1': y[d][garde]})
    for Y in COUPURES:
        m = (y <= Y - AN0).astype(np.int64)
        sortie['c%d' % Y] = (np.add.reduceat(n.astype(np.int64) * m, d)[garde] if len(d) else np.zeros(0, np.int64)).astype(np.uint32)
    with open(chemin + '.tmp', 'wb') as f:
        np.savez(f, **sortie)
    remplacer(chemin + '.tmp', chemin)
    stats = {'deplies': deplies, 'paires': int(len(d)), 'uniques': int((ntot == 1).sum()), 'gardees': int(garde.sum())}
    ecrire_json(chemin + '.json', stats)
    return j, r0, r1, stats


def blocs_graphe():
    ptr = np.load(os.path.join(SORTIE, 'post_ptr.npy'))
    NN = len(ptr) - 1
    blocs, a = [], 0
    while a < NN:
        b = int(np.searchsorted(ptr, ptr[a] + PLACES_PAR_BLOC, side='right')) - 1
        b = min(max(b, a + 1), NN)
        blocs.append((a, b))
        a = b
    return blocs


def graphe():
    tr = lire_json(os.path.join(TRAVAIL, 'tranches.json'))
    S = len(tr['bornes']) - 1
    blocs = blocs_graphe()
    dossier = os.path.join(TRAVAIL, 'graphe')
    os.makedirs(dossier, exist_ok=True)
    taches = [(j, a, b, os.path.join(dossier, 't%d_b%05d.npz' % (j, ib))) for j in range(S) for ib, (a, b) in enumerate(blocs)]
    reste = [t for t in taches if not os.path.exists(t[3] + '.json')]
    journal('graphe : %d tranches × %d blocs de nœuds = %d morceaux, %d à faire' % (S, len(blocs), len(taches), len(reste)))
    t0, c = time.time(), collections.Counter()

    def rappel(r):
        j, a, b, s = r
        c.update(s)
        c['morceaux'] += 1
        if c['morceaux'] % 50 == 0 or c['morceaux'] == len(reste):
            journal('  %d / %d morceaux ; %d couples dépliés, %d paires dont %d gardées (n ≥ 2) ; %.0f s'
                    % (c['morceaux'], len(reste), c['deplies'], c['paires'], c['gardees'], time.time() - t0))
    bassin(_graphe_bloc, reste, rappel, init=_init_graphe)
    journal('graphe : fait en %.0f s' % (time.time() - t0))


# ---------------------------------------------------------------- étape 6 : assemblage
def _fichiers_assemblage(NN, E):
    """Tableaux de sortie de l'assemblage : (nom, type, forme)."""
    l = [('voisin.npy', np.uint32, (E,)), ('n.npy', np.uint32, (E,)), ('an1.npy', np.uint8, (E,))]
    l += [('c%d.npy' % Y, np.uint32, (E,)) for Y in COUPURES]
    l += [('deg.npy', np.uint32, (NN,)), ('theme_dominant.npy', np.int32, (NN,)),
          ('sq_tout.npy', np.uint32, (NN, K_SQ)), ('sq_tout_n.npy', np.uint32, (NN, K_SQ))]
    l += [('deg%d.npy' % Y, np.uint32, (NN,)) for Y in COUPURES]
    l += [('sq_%d.npy' % Y, np.uint32, (NN, K_SQ)) for Y in COUPURES]
    return l


def _init_assemblage(S):
    ETAT['S'] = S
    ETAT['NT'], ETAT['NN'] = _noeuds_compte()
    C = np.load(os.path.join(SORTIE, 'noeuds_comptes.npz'))
    ETAT['n'] = C['n'].astype(np.float64)
    ETAT['nY'] = {Y: C['c%d' % Y].astype(np.float64) for Y in COUPURES}
    tot_an = C['places_par_code_annee']
    ETAT['N'] = float(tot_an.sum())
    ETAT['NY'] = {Y: float(tot_an[:Y - AN0 + 1].sum()) for Y in COUPURES}
    ETAT['mm'] = {nom[:-4]: np.load(os.path.join(GRAPHE, nom), mmap_mode='r+') for nom, _, _ in _fichiers_assemblage(1, 1)}


def _top_k(r, cle, valide, nb):
    """Rang de chaque entrée dans sa ligne selon cle décroissante ; seules les K_SQ premières entrées valides."""
    o = np.lexsort((-np.where(valide, cle, -np.inf), r))
    rs = r[o]
    debut = np.concatenate([[0], np.cumsum(np.bincount(rs, minlength=nb))[:-1]])
    rang = np.arange(len(o)) - debut[rs]
    garde = (rang < K_SQ) & valide[o]
    return o[garde], rs[garde], rang[garde]


def _assembler_bloc(tache):
    ib, a, b, s0, s1 = tache
    S, NT, mm = ETAT['S'], ETAT['NT'], ETAT['mm']
    dossier = os.path.join(TRAVAIL, 'graphe')
    morceaux = [np.load(os.path.join(dossier, 't%d_b%05d.npz' % (j, ib))) for j in range(S)]
    r = np.concatenate([m['r'] for m in morceaux]).astype(np.int64)
    o = np.argsort(r, kind='stable')                 # tranches dans l'ordre : voisins croissants dans chaque ligne
    r = r[o]
    d = {k: np.concatenate([m[k] for m in morceaux])[o] for k in ['v', 'n', 'an1'] + ['c%d' % Y for Y in COUPURES]}
    tt = {k: np.concatenate([m[k] for m in morceaux]) for k in ('tt_a', 'tt_b', 'tt_an', 'tt_n')}
    f_tt = os.path.join(TRAVAIL, 'tt', '%05d.npz' % ib)
    with open(f_tt + '.tmp', 'wb') as f:
        np.savez(f, **tt)
    remplacer(f_tt + '.tmp', f_tt)
    nb = b - a
    if len(r) != s1 - s0:
        raise RuntimeError('bloc %d : %d entrées, %d attendues' % (ib, len(r), s1 - s0))
    for k in ['voisin', 'n', 'an1'] + ['c%d' % Y for Y in COUPURES]:
        mm[k][s0:s1] = d['v' if k == 'voisin' else k]
    mm['deg'][a:b] = np.bincount(r, minlength=nb)
    v = d['v'].astype(np.int64)
    nab = d['n'].astype(np.float64)
    # squelette complet : G = n·ln(n/attendu), attendu = nA·nB/N
    att = ETAT['n'][r + a] * ETAT['n'][v] / ETAT['N']
    G = nab * np.log(nab / att)
    sel, rs, rang = _top_k(r, G, G > 0, nb)
    bloc_sq = np.full((nb, K_SQ), VIDE, dtype=np.uint32)
    bloc_n = np.zeros((nb, K_SQ), dtype=np.uint32)
    bloc_sq[rs, rang] = v[sel]
    bloc_n[rs, rang] = d['n'][sel]
    mm['sq_tout'][a:b] = bloc_sq
    mm['sq_tout_n'][a:b] = bloc_n
    # squelettes figés : seuls les comptes jusqu'à fin Y, liens n ≥ 2 à cette date
    for Y in COUPURES:
        cY = d['c%d' % Y].astype(np.float64)
        nY = ETAT['nY'][Y]
        mm['deg%d' % Y][a:b] = np.bincount(r[cY >= 2], minlength=nb)
        with np.errstate(divide='ignore', invalid='ignore'):
            GY = np.where(cY >= 2, cY * np.log(cY * ETAT['NY'][Y] / (nY[r + a] * nY[v])), -np.inf)
        sel, rs, rang = _top_k(r, GY, np.isfinite(GY) & (GY > 0), nb)
        bloc_sq = np.full((nb, K_SQ), VIDE, dtype=np.uint32)
        bloc_sq[rs, rang] = v[sel]
        mm['sq_%d' % Y][a:b] = bloc_sq
    # thème dominant (le thème le plus souvent porté avec ce nœud ; un thème est son propre dominant)
    mt = v < NT
    dm = np.full(nb, -1, dtype=np.int32)
    if mt.any():
        o2 = np.lexsort((-nab[mt], r[mt]))
        rr = r[mt][o2]
        prem = np.concatenate([[True], rr[1:] != rr[:-1]])
        dm[rr[prem]] = v[mt][o2][prem]
    ici = np.arange(a, b)
    dm[ici < NT] = ici[ici < NT]
    mm['theme_dominant'][a:b] = dm
    for x in mm.values():
        x.flush()
    return ib, len(r)


def assemblage():
    import pyarrow as pa
    import pyarrow.parquet as pq
    prevoir(SORTIE, GRAPHE)
    tr = lire_json(os.path.join(TRAVAIL, 'tranches.json'))
    S = len(tr['bornes']) - 1
    blocs = blocs_graphe()
    NT, NN = _noeuds_compte()
    dossier = os.path.join(TRAVAIL, 'graphe')
    stats = [[lire_json(os.path.join(dossier, 't%d_b%05d.npz.json' % (j, ib))) for j in range(S)] for ib in range(len(blocs))]
    if any(s is None for l in stats for s in l):
        raise RuntimeError('graphe incomplet : relancer « graphe »')
    taille = [sum(s['gardees'] for s in l) for l in stats]
    E = int(sum(taille))
    decal = np.concatenate([[0], np.cumsum(taille)]).astype(np.int64)
    tot = collections.Counter()
    for l in stats:
        for s in l:
            tot.update(s)
    journal('assemblage : %d couples dépliés, %d paires orientées distinctes, dont %d portées par une seule publication '
            '(écartées du graphe, retrouvables par l\'index inversé) ; %d gardées' % (tot['deplies'], tot['paires'], tot['uniques'], E))
    for nom, dt, forme in _fichiers_assemblage(NN, E):
        f = os.path.join(GRAPHE, nom)
        if not os.path.exists(f):
            x = np.lib.format.open_memmap(f, mode='w+', dtype=dt, shape=forme)
            del x
    os.makedirs(os.path.join(TRAVAIL, 'tt'), exist_ok=True)
    suivi = os.path.join(TRAVAIL, 'assemblage.json')
    etat = lire_json(suivi, {'fait': []})
    fait = set(etat['fait'])
    taches = [(ib, a, b, int(decal[ib]), int(decal[ib + 1])) for ib, (a, b) in enumerate(blocs) if ib not in fait]
    journal('assemblage : %d blocs à faire sur %d' % (len(taches), len(blocs)))
    t0 = time.time()

    def rappel(r):
        etat['fait'].append(r[0])
        if len(etat['fait']) % 20 == 0 or len(etat['fait']) == len(blocs):
            ecrire_json(suivi, etat)
            journal('  assemblage : %d / %d blocs, %.0f s' % (len(etat['fait']), len(blocs), time.time() - t0))
    bassin(_assembler_bloc, taches, rappel, init=_init_assemblage, initargs=(S,))
    ecrire_json(suivi, etat)
    deg = np.load(os.path.join(GRAPHE, 'deg.npy'))
    ptr = np.concatenate([[0], np.cumsum(deg.astype(np.int64))])
    if ptr[-1] != E:
        raise RuntimeError('assemblage : %d entrées comptées, %d attendues' % (ptr[-1], E))
    sauver_npy(os.path.join(GRAPHE, 'ptr.npy'), ptr)
    # paires de thèmes par année
    f_tt = os.path.join(SORTIE, 'themes_paires_annees.parquet')
    m = [np.load(os.path.join(TRAVAIL, 'tt', '%05d.npz' % ib)) for ib in range(len(blocs))]
    an = np.concatenate([x['tt_an'] for x in m]).astype(np.int16)
    pq.write_table(pa.table({'a': np.concatenate([x['tt_a'] for x in m]), 'b': np.concatenate([x['tt_b'] for x in m]),
                             'annee': np.where(an == AN_INCONNU, 0, an + AN0).astype(np.int16),
                             'n': np.concatenate([x['tt_n'] for x in m])}), f_tt + '.tmp', compression='zstd')
    remplacer(f_tt + '.tmp', f_tt)
    ecrire_noeuds()
    journal('assemblage : fait, %d entrées orientées (%d liens), %.0f s' % (E, E // 2, time.time() - t0))


def ecrire_noeuds():
    import pyarrow as pa
    import pyarrow.parquet as pq
    prevoir(SORTIE)
    themes = themes_liste()
    NT, NN = _noeuds_compte()
    voc = pq.read_table(os.path.join(SORTIE, 'vocabulaire.parquet'), columns=['mot']).column('mot').to_pylist()
    C = np.load(os.path.join(SORTIE, 'noeuds_comptes.npz'))
    dom = np.load(os.path.join(GRAPHE, 'theme_dominant.npy'))
    info = [t[1] for t in themes]
    dd = np.where(dom >= 0, dom, 0)

    def champ(c):
        return [info[x][c] if x >= 0 else '' for x in dom.tolist()]
    an1 = C['an1'].astype(np.int16)
    cols = {'noeud': np.arange(NN, dtype=np.uint32),
            'cle': [t[0] for t in themes] + ['K%d' % i for i in range(len(voc))],
            'type': ['theme'] * NT + ['mot'] * len(voc),
            'nom': [t[1]['nom'] for t in themes] + voc,
            'n': C['n'], 'an1': np.where(an1 == AN_INCONNU, 0, an1 + AN0).astype(np.int16)}
    for Y in COUPURES:
        cols['n%d' % Y] = C['c%d' % Y]
    cols['deg'] = np.load(os.path.join(GRAPHE, 'deg.npy'))
    cols['domaine'], cols['champ'], cols['sous_champ'] = champ('domaine'), champ('champ'), champ('sous_champ')
    cols['theme_dominant'] = [themes[x][0] if x >= 0 else '' for x in dd.tolist()]
    cols['theme_dominant'] = [c if dom[i] >= 0 else '' for i, c in enumerate(cols['theme_dominant'])]
    f = os.path.join(SORTIE, 'noeuds.parquet')
    pq.write_table(pa.table(cols), f + '.tmp', compression='zstd')
    remplacer(f + '.tmp', f)


def construire(seuil=None):
    t0 = time.time()
    proprietaires()
    vocabulaire(seuil)
    if not os.path.exists(os.path.join(SORTIE, 'vocabulaire.json')):
        return
    if not lire_json(os.path.join(TRAVAIL, 'postings.json'), {}).get('fait'):   # ensuite, travail/index peut être vidé
        index()
        postings()
    if not os.path.exists(os.path.join(SORTIE, 'noeuds.parquet')):   # graphe assemblé : ses morceaux ont pu être effacés
        graphe()
        assemblage()
    journal('construire : tout est prêt (%.0f s pour cette passe)' % (time.time() - t0))


# ================================================================ lecture (requêtes)
def _table(chemin):
    """Un tableau de liens_reels/ mappé en lecture ; s'il n'est pas sur ce disque, une erreur qui dit lequel manque."""
    f = os.path.join(SORTIE, chemin)
    if not os.path.exists(f):
        raise SystemExit(json.dumps({'erreur': 'table absente de cette carte : liens_reels/' + chemin}, ensure_ascii=False))
    return np.load(f, mmap_mode='r')


class _Tables(dict):
    """{année ou 'tout': table}, ouverte à la première lecture."""

    def __init__(self, modele):
        super().__init__()
        self.modele = modele

    def __missing__(self, Y):
        self[Y] = x = _table(self.modele % Y)
        return x


class Graphe:
    """Accès en lecture : tout est mappé, rien n'est chargé en entier ; une table n'est ouverte qu'à sa première lecture
    (une carte réduite peut donc ne pas les avoir toutes)."""
    TABLES = {'ptr': 'graphe/ptr.npy', 'voisin': 'graphe/voisin.npy', 'n': 'graphe/n.npy', 'an1': 'graphe/an1.npy', 'deg': 'graphe/deg.npy',
              'sq_n': 'graphe/sq_tout_n.npy', 'dom': 'graphe/theme_dominant.npy', 'post_ptr': 'post_ptr.npy', 'post': 'post.npy'}
    PUBLICATIONS = ('post.npy', 'post_ptr.npy', 'places_annee.npy', 'places_cites.npy', 'places_gidx.npy', 'proprio.npy', 'fichiers.json')
    edition = None                                     # ce que dit de lui l'édition portable lue (portable.py) ; None = données complètes

    def __getattr__(self, nom):
        if nom not in Graphe.TABLES:
            raise AttributeError(nom)
        x = _table(Graphe.TABLES[nom])
        setattr(self, nom, x)
        return x

    def publications(self):
        """Vrai si TOUTE la liste des publications de chaque notion est là (comptes exacts, numéros W) ; une liste à moitié copiée
        compte comme absente, et l'avertissement nomme ce qui manque."""
        manque = [x for x in Graphe.PUBLICATIONS if not os.path.exists(os.path.join(SORTIE, x))] + ([] if os.path.exists(GARDES) else [os.path.basename(GARDES)])
        if 0 < len(manque) <= len(Graphe.PUBLICATIONS):
            avertir(self, 'liste des publications incomplète, donc laissée de côté ; il manque : ' + ', '.join(manque))
        return not manque

    def __init__(self):
        import pyarrow.parquet as pq
        self.pq = pq
        self.dossier = SORTIE
        if not os.path.exists(os.path.join(SORTIE, 'noeuds_comptes.npz')):
            import portable
            la = os.environ.get('COSMOS_PORTABLE') or portable.editions()
            raise SystemExit(json.dumps({'erreur': 'pas encore dans cette édition : elle répond à lien, absents, voisins, chaine, trouver, cite, citee, flux et absents_cit ; cette commande demande '
                                                   'les données complètes (brut/_cosmos/liens_reels), qui ne sont pas sur cette machine' if la else
                                                   'aucune donnée du cosmos sur cette machine : installer l\'édition portable (cosmos/PORTABLE.md)',
                                         'pas_dans_cette_edition': True}, ensure_ascii=False))
        self.NT, self.NN = _noeuds_compte()
        self.c, self.degY, self.sq = _Tables('graphe/c%s.npy'), _Tables('graphe/deg%s.npy'), _Tables('graphe/sq_%s.npy')
        Cn = np.load(os.path.join(SORTIE, 'noeuds_comptes.npz'))
        self.cpt = Cn['n']
        self.cptY = {Y: Cn['c%d' % Y] for Y in COUPURES}
        tot = Cn['places_par_code_annee']
        self.N = float(tot.sum())
        self.NY = {Y: float(tot[:Y - AN0 + 1].sum()) for Y in COUPURES}
        self._noeuds = None
        self.themes = themes_liste()

    @property
    def noeuds(self):
        if self._noeuds is None:
            self._noeuds = self.pq.read_table(os.path.join(self.dossier, 'noeuds.parquet'),
                                              columns=['cle', 'type', 'nom', 'champ', 'sous_champ', 'domaine']).combine_chunks()
            # recollée : lue en 15 morceaux, chaque « take » de decrire les parcourt tous (mesuré le 22/12/2026 sur
            # 1 885 770 nœuds : 60,4 ms par appel contre 0,32 ms ; le recollage coûte 0,06 s une fois et 50 Mo le temps de la copie)
        return self._noeuds

    def decrire(self, ids, court=True):
        import pyarrow as pa
        ids = [int(x) for x in ids]
        t = self.noeuds.take(pa.array(ids, type=pa.int64())).to_pylist()
        out = []
        for i, x in zip(ids, t):
            d = {'cle': x['cle'], 'nom': x['nom'], 'n': int(self.cpt[i])}
            if not court:
                d.update({'type': x['type'], 'champ': x['champ'], 'sous_champ': x['sous_champ'], 'domaine': x['domaine'],
                          'liens': int(self.deg[i])})
            else:
                d['champ'] = x['champ']
            out.append(d)
        return out

    def ligne(self, x):
        a, b = int(self.ptr[x]), int(self.ptr[x + 1])
        return a, b

    def chercher_dans_ligne(self, x, cibles):
        """Position (absolue) de chaque cible dans la ligne de x, ou -1."""
        a, b = self.ligne(x)
        cibles = np.asarray(cibles, dtype=np.int64)
        if b == a or len(cibles) == 0:
            return np.full(len(cibles), -1, dtype=np.int64)
        v = self.voisin[a:b]
        p = np.searchsorted(v, cibles)
        p = np.minimum(p, b - a - 1)
        trouve = np.asarray(v[p]).astype(np.int64) == cibles
        return np.where(trouve, p + a, -1)

    def places(self, x):
        return np.asarray(self.post[int(self.post_ptr[x]):int(self.post_ptr[x + 1])])

    # ---- ce que lisent « lien », « voisins », « absents » et « chaine ». L'édition portable (portable.py) refait ces méthodes sur ses
    #      fichiers compacts, avec les mêmes réponses ; tout le reste des commandes est commun.
    def vocabulaire(self, con):
        """Pour « trouver » : la table des notions, celle des mots, et le seuil."""
        return ["read_parquet('%s')" % os.path.join(SORTIE, x).replace('\\', '/') for x in ('noeuds.parquet', 'mots.parquet')] + [
            lire_json(os.path.join(SORTIE, 'vocabulaire.json'))['seuil']]

    def tranches(self):
        """Vrai si le compte exact de tous les candidats d'un coup est possible (travail/tranche_*)."""
        return os.path.exists(os.path.join(TRAVAIL, 'tranches.json'))

    def compte_graphe(self, x, cibles, Y=None):
        """Publications communes à x et à chaque cible selon le graphe (0 = moins de 2), jusqu'à fin Y si donné."""
        p = self.chercher_dans_ligne(x, cibles)
        n = np.zeros(len(p), dtype=np.int64)
        if (p >= 0).any():
            n[p >= 0] = np.asarray((self.n if Y is None else self.c[Y])[p[p >= 0]])
        return n

    def comptes_exacts(self, X, C, Y=None, fils=1):
        """_voisinage_exact, pour les seuls nœuds C (dans leur ordre)."""
        return {k: v[C] for k, v in _voisinage_exact(self, X, Y, fils=fils).items()}

    def voisinage(self, X, n_min):
        """Tous les voisins de X : (nœuds croissants, publications communes, code de la première année, nombre de liens)."""
        if n_min <= 1:                                 # le graphe ne garde que n ≥ 2 : liens à une publication recomptés
            ex = _voisinage_exact(self, X, an1=True, fils=fils_lecture())
            ex['total'][X] = 0
            v = np.nonzero(ex['total'])[0].astype(np.int64)
            return v, ex['total'][v].astype(np.float64), ex['an1'][v].astype(np.int64), len(v)
        a, b = self.ligne(X)
        return (np.asarray(self.voisin[a:b]).astype(np.int64), np.asarray(self.n[a:b]).astype(np.float64),
                np.asarray(self.an1[a:b]).astype(np.int64), b - a)

    def cites_de(self, places):
        return np.asarray(np.load(os.path.join(SORTIE, 'places_cites.npy'), mmap_mode='r')[places]).astype(np.int64)

    def numeros_de(self, places):
        """Le numéro W de chacune de ces publications."""
        g = np.asarray(np.load(os.path.join(SORTIE, 'places_gidx.npy'), mmap_mode='r')[places]).astype(np.int64)
        return np.asarray(np.load(GARDES, mmap_mode='r')[g]).astype(np.int64)

    def plus_citees(self, x, k):
        """(numéros W, citations) des k publications de x les plus citées, à égalité le plus petit numéro W ; et leur nombre en tout."""
        p = np.sort(self.places(x))
        c = self.cites_de(p)
        o = _premiers(k, -c, numero=lambda i: self.numeros_de(p[i]))
        return self.numeros_de(p[o]), c[o], len(p)

    def citations(self):
        return Citations()

    def suite(self, demande):
        """La demande en cours en contient une autre, déjà faite : elle reprend son nom, et garde ce que l'autre a lu."""
        self.demande = demande

    def maillon(self, a, b):
        """(publications communes, code de la première année) d'un lien du graphe."""
        p = self.chercher_dans_ligne(a, [b])[0]
        return (int(self.n[p]), int(self.an1[p])) if p >= 0 else (0, AN_INCONNU)

    def en_commun(self, a, b):
        """Publications qui portent a et b : leurs codes d'année, et les exemples à montrer."""
        commun = np.intersect1d(self.places(a), self.places(b), assume_unique=True)
        lire = lambda f, p: np.asarray(np.load(os.path.join(SORTIE, f), mmap_mode='r')[p]).astype(np.int64)
        ans = lire('places_annee.npy', commun)
        if not len(commun):
            return ans, []
        # gardes_ids.npy est trié : le rang d'une publication y suit son numéro W
        return ans, _titres(self, commun[_exemples(ans, lire('places_cites.npy', commun), lambda i: lire('places_gidx.npy', commun[i]))].tolist())


def _premiers(k, *cles, numero):
    """Indices des k premiers éléments selon ces clés, la première d'abord ; à égalité, le plus petit numéro W. Les numéros ne sont lus
    que pour les éléments au moins aussi bien classés que le k-ième (des millions de publications communes entre deux gros thèmes)."""
    o = np.lexsort(cles[::-1])
    if len(o) > k:
        avant, egal = np.zeros(len(o), dtype=bool), np.ones(len(o), dtype=bool)
        for c in cles:
            avant |= egal & (c < c[o[k - 1]])
            egal &= c == c[o[k - 1]]
        o = np.nonzero(avant | egal)[0]
    return o[np.lexsort((numero(o),) + tuple(c[o] for c in cles[::-1]))][:k]


def _exemples(ans, cites, numero):
    """Les publications à montrer pour un lien : les 5 plus citées, puis les 3 plus anciennes (indices)."""
    a = _premiers(5, -cites, numero=numero)
    return np.concatenate([a, [i for i in _premiers(3, ans, -cites, numero=numero) if i not in set(a.tolist())]]).astype(np.int64)


def ouvrir():
    """Le graphe que lisent les réponses : les données complètes si elles sont là, sinon l'édition portable installée (portable.py ;
    mode d'emploi : PORTABLE.md). COSMOS_PORTABLE=<dossier d'une édition> impose cette édition-là."""
    if os.environ.get('COSMOS_PORTABLE') or not os.path.exists(os.path.join(SORTIE, 'noeuds.parquet')):
        import portable
        G = portable.ouvrir(sys.modules[__name__])
        if G is not None:
            return G
    return Graphe()


def _tranches_lues():
    """Les tranches de nœuds (travail/tranche_*) : la liste des nœuds de chaque place, pour les comptes exacts."""
    tr = lire_json(os.path.join(TRAVAIL, 'tranches.json'))
    if not tr:
        raise SystemExit(json.dumps({'erreur': 'travail/tranches.json absent : les tranches de nœuds (travail/tranche_*) '
                                               'servent aux comptes exacts ; relancer « construire »'}, ensure_ascii=False))
    return [(np.load(os.path.join(TRAVAIL, 'tranche_%d_ptr.npy' % j), mmap_mode='r'),
             np.memmap(os.path.join(TRAVAIL, 'tranche_%d.bin' % j), dtype=np.uint32, mode='r'))
            for j in range(len(tr['bornes']) - 1)]


LECTURE_HASARD = 4e-4                      # secondes pour lire une place au hasard (deux lectures) ; en série : 1 Go/s


def _serie(ptr, don, places, bloc=2_000_000):
    """Comme _deplier, pour des places CROISSANTES (répétitions permises) et nombreuses : lit les fichiers dans l'ordre du
    disque, par gros morceaux contigus, au lieu de deux lectures au hasard par place. Un morceau où peu de places sont
    demandées est lu au hasard si c'est moins cher (LECTURE_HASARD ; mesuré le 22/12/2026, disque partagé)."""
    def morceau(m, a, b):
        return np.fromfile(m.filename, dtype=m.dtype, count=b - a, offset=int(m.offset) + a * m.dtype.itemsize)
    places = np.asarray(places, dtype=np.int64)
    i = 0
    while i < len(places):
        p0 = int(places[i])
        j = int(np.searchsorted(places, p0 + bloc))
        q = places[i:j]
        p1 = int(q[-1]) + 1
        d0, d1 = int(ptr[p0]), int(ptr[p1])
        octets = (p1 - p0) * ptr.dtype.itemsize + (d1 - d0) * don.dtype.itemsize
        if len(q) * LECTURE_HASARD < octets / 1e9:
            for k, v in _deplier(ptr, don, q):
                yield i + k, v
        else:
            pt = morceau(ptr, p0, p1 + 1).astype(np.int64) - d0
            dt = morceau(don, d0, d1)
            st = pt[q - p0]
            ln = pt[q - p0 + 1] - st
            tot = int(ln.sum())
            if tot:
                yield np.repeat(np.arange(i, j), ln), dt[np.repeat(st - (np.cumsum(ln) - ln), ln) + np.arange(tot)]
        i = j


def _reduire(cles, poids):
    """Clés triées sans répétition et somme des poids de chacune."""
    o = np.argsort(cles, kind='stable')
    cles, poids = cles[o], poids[o]
    d = np.nonzero(np.concatenate([[True], cles[1:] != cles[:-1]]))[0] if len(cles) else np.zeros(0, dtype=np.int64)
    return cles[d], (np.add.reduceat(poids, d) if len(d) else poids)


def compter_en_masse(G, places, groupes, NG, budget=16_000_000):
    """Pour chaque groupe de places, combien de ses places portent chaque nœud (une place répétée compte autant de fois) :
    le compte de _voisinage_exact ou de Citations.compter_noeuds pour des centaines de sources en UN passage sur les
    tranches de nœuds. places, groupes (0 à NG − 1) : couples dans un ordre quelconque. Rend (ptr, noeud, n) : les nœuds
    du groupe g, croissants, sont noeud[ptr[g]:ptr[g + 1]]. Au plus « budget » triplets en mémoire avant réduction."""
    if getattr(G, '_tr', None) is None:
        G._tr = _tranches_lues()
    cle, poids = _reduire(np.asarray(places, dtype=np.int64) * NG + np.asarray(groupes, dtype=np.int64), np.ones(len(places), dtype=np.int64))
    pl, gr = cle // NG, cle % NG                                      # places croissantes
    del cle
    cles, ns = [], []
    for tp, td in G._tr:
        k_acc, n_acc, tot = [], [], 0
        for i, v in _serie(tp, td, pl):
            k_acc.append(gr[i] * G.NN + v)
            n_acc.append(poids[i])
            tot += len(v)
            if tot > budget:
                k, n = _reduire(np.concatenate(k_acc), np.concatenate(n_acc))
                k_acc, n_acc, tot = [k], [n], 0
        if k_acc:
            k, n = _reduire(np.concatenate(k_acc), np.concatenate(n_acc))
            cles.append(k)
            ns.append(n)
    k = np.concatenate(cles or [np.zeros(0, dtype=np.int64)])
    n = np.concatenate(ns or [np.zeros(0, dtype=np.int64)])
    o = np.argsort(k, kind='stable')
    k, n = k[o], n[o]
    return np.searchsorted(k, np.arange(NG + 1, dtype=np.int64) * G.NN), (k % G.NN).astype(np.uint32), n.astype(np.uint32)


def fils_lecture(demande=None):
    """Combien de lectures de places en vol à la fois pour un compte exact : la demande, sinon la variable
    d'environnement COSMOS_FILS_LECTURE, sinon FILS_LECTURE ; 32 au plus. Une seule tant que le drapeau de jeu existe
    (aucune lecture lourde pendant une partie). Un fil n'attend que le disque et ne compte rien : ce réglage ne demande
    pas un cœur de plus."""
    if en_pause(DRAPEAU_JEU):
        return 1
    return max(1, min(32, int(demande or os.environ.get('COSMOS_FILS_LECTURE') or FILS_LECTURE)))


def _voisinage_exact(G, X, Y=None, an1=False, fils=1):
    """Comptes EXACTS des publications qui portent X et chaque nœud (tableaux de longueur NN ; la case X = nX) :
    'total' = toutes (années inconnues comprises) ; si Y : 'avant' = année connue ≤ Y, 'apres' = année connue > Y
    (les publications sans année ne sont ni avant ni après) ; an1=True : 'an1' = plus petit code d'année commun.
    Le graphe ne garde que n ≥ 2 : seul ce compte distingue 0 de 1. Coût : une lecture des nœuds des places de X.
    fils > 1 : les places sont lues par morceaux de PAS_LECTURE dans plusieurs fils, donc plusieurs lectures sont en
    vol à la fois (mesuré le 22/12/2026 : une lecture au hasard coûte ~100 µs d'attente du disque et presque pas de
    processeur). Le compte ne dépend pas de l'ordre d'arrivée — additions d'entiers et minimums — donc la réponse est
    la même, bit pour bit, avec 1 fil et avec N."""
    if getattr(G, '_tr', None) is None:
        G._tr = _tranches_lues()
    an = np.load(os.path.join(SORTIE, 'places_annee.npy'), mmap_mode='r')
    PX = G.places(X).astype(np.int64)
    yr = np.asarray(an[PX]).astype(np.int64)
    NN = G.NN
    out = {'total': np.zeros(NN, dtype=np.int64)}
    if Y is not None:
        lim = int(Y) - AN0
        out['avant'], out['apres'] = np.zeros(NN, dtype=np.int64), np.zeros(NN, dtype=np.int64)
    if an1:
        out['an1'] = np.full(NN, AN_INCONNU, dtype=np.uint8)

    def compter(i, v):
        v = v.astype(np.int64)
        out['total'] += np.bincount(v, minlength=NN)
        if Y is not None:
            y = yr[i]
            out['avant'] += np.bincount(v[y <= lim], minlength=NN)
            out['apres'] += np.bincount(v[(y > lim) & (y != AN_INCONNU)], minlength=NN)
        if an1:
            np.minimum.at(out['an1'], v, yr[i].astype(np.uint8))

    if int(fils) <= 1:
        for tp, td in G._tr:
            for i, v in _deplier(tp, td, PX):
                compter(i, v)
        return out
    import concurrent.futures

    def lire(tache):                                   # dans un fil : rien que la lecture ; le compte reste au fil principal
        j, a = tache
        tp, td = G._tr[j]
        return [(i + a, v) for i, v in _deplier(tp, td, PX[a:a + PAS_LECTURE])]

    taches = [(j, a) for j in range(len(G._tr)) for a in range(0, len(PX), PAS_LECTURE)]
    attente, n = [], 0
    with concurrent.futures.ThreadPoolExecutor(int(fils)) as bassin_fils:
        for lot in bassin_fils.map(lire, taches):
            attente += lot
            n += sum(len(v) for _, v in lot)
            if n >= PAQUET_LECTURE:
                compter(np.concatenate([i for i, _ in attente]), np.concatenate([v for _, v in attente]))
                attente, n = [], 0
    if attente:
        compter(np.concatenate([i for i, _ in attente]), np.concatenate([v for _, v in attente]))
    return out


def _resoudre(G, texte):
    """« T10725 », « K123 » ou un nom → numéro de nœud. Un nom qui n'existe pas tel quel est remplacé par le plus proche :
    c'est noté dans G.avertissements (rendu dans le champ « avertissement » de la réponse), comme un homonyme
    thème / mot-clé."""
    import re
    t = texte.strip()
    if not hasattr(G, 'avertissements'):
        G.avertissements = []
    if re.fullmatch(r'T\d+', t):
        for i, (cle, _) in enumerate(G.themes):
            if cle == t:
                return i
        raise SystemExit(json.dumps({'erreur': 'thème inconnu : ' + t}, ensure_ascii=False))
    if re.fullmatch(r'K\d+', t):
        i = int(t[1:]) + G.NT
        if i >= G.NN:
            raise SystemExit(json.dumps({'erreur': 'mot-clé inconnu : ' + t}, ensure_ascii=False))
        return i
    r = trouver(t, k=5, G=G)['resultats']
    r = [x for x in r if x.get('noeud') is not None]
    if not r:
        raise SystemExit(json.dumps({'erreur': 'rien trouvé pour « %s » (essayer « trouver »)' % t}, ensure_ascii=False))
    x = r[0]
    if x['correspondance'] != 'exacte':
        G.avertissements.append('« %s » n\'existe pas tel quel : compris comme « %s » (%s, correspondance %s) ; autres : %s'
                                % (t, x['nom'], x['cle'], x['correspondance'],
                                   ', '.join('%s (%s)' % (y['nom'], y['cle']) for y in r[1:]) or 'aucun'))
    else:
        autres = [y for y in r[1:] if y['correspondance'] == 'exacte']
        if autres:
            G.avertissements.append('« %s » : %s (%s, n = %d) pris ; même nom aussi pour %s'
                                    % (t, x['nom'], x['cle'], x['n'],
                                       ', '.join('%s (%s, n = %d)' % (y['type'], y['cle'], y['n']) for y in autres)))
    return x['noeud']


def _debut(G, *demande, **options):
    """Début d'une requête : avertissements remis à zéro, et la demande notée comme on la taperait (options={nom: (valeur,
    valeur par défaut)} : les réglages par défaut n'y sont pas). Une édition portable la recopie dans sa réponse."""
    G.avertissements = []
    G.demande = _noter(demande, options)
    return G


def _noter(demande, options):
    mots, reglages = [str(x) for x in demande[1:]], []
    for nom, (v, defaut) in options.items():
        if v is not None and v != defaut:
            reglages += ['--' + nom.replace('_', '-')] + ([] if v is True else [str(v)])
    return [str(x) for x in demande[:1]] + (reglages + ['--'] + mots if any(x.startswith('-') for x in mots) else mots + reglages)


def avertir(G, texte):
    """Ajoute un avertissement à la réponse en cours, une seule fois."""
    if not hasattr(G, 'avertissements'):
        G.avertissements = []
    if texte not in G.avertissements:
        G.avertissements.append(texte)


def _fin(G, res):
    """Fin d'une requête : avertissements de résolution des noms ajoutés à la réponse, et l'édition portable si c'est elle qui répond."""
    if getattr(G, 'avertissements', None):
        res['avertissement'] = ' ; '.join(G.avertissements)
    if getattr(G, 'edition', None):
        G.signer(res)
    return res


LN2_HAUT, LN2_BAS = 0.6931471803691238, 1.9082149292705877e-10


def _ln(x):
    """Logarithme népérien (x > 0) fait seulement d'opérations que toute machine arrondit pareil (+, −, ×, ÷). np.log, lui, change de
    dernier chiffre selon le processeur et le système : deux scores presque égaux pourraient alors sortir dans un autre ordre."""
    m, e = np.frexp(np.asarray(x, dtype=np.float64))
    bas = m < 0.7071067811865476
    m, e = np.where(bas, m * 2.0, m), e - bas
    s = (m - 1.0) / (m + 1.0)                          # ln m = 2·(s + s³/3 + s⁵/5 + …), |s| < 0,172
    z = s * s
    p = np.full(np.shape(z), 1.0 / 25)
    for k in range(23, 0, -2):
        p = p * z + 1.0 / k
    return e * LN2_HAUT + (2.0 * s * p + e * LN2_BAS)


def trouver(texte, k=10, G=None):
    """Recherche tolérante dans les noms des nœuds (thèmes et mots-clés gardés) et dans tout le vocabulaire."""
    import re
    q = re.sub(r'\s+', ' ', texte.strip().lower())
    G = G or ouvrir()
    if getattr(G, 'edition', None):                      # elle a retiré des noms les adresses mail et les numéros de téléphone
        q = G.montre(q)
    mots = [m for m in re.split(r'[^\w]+', q) if m]
    con = duck(G.dossier)
    f, fm, seuil = G.vocabulaire(con)
    ql = q.replace("'", "''")
    tous = ' AND '.join("lower(nom) LIKE '%%%s%%'" % m.replace("'", "''") for m in mots) or 'false'
    req = f"""
      SELECT noeud, cle, type, nom, n, an1, champ,
             CASE WHEN lower(nom) = '{ql}' THEN 4 WHEN lower(nom) LIKE '{ql}%' THEN 3
                  WHEN lower(nom) LIKE '%{ql}%' THEN 2 WHEN {tous} THEN 1 ELSE 0 END AS rang,
             jaro_winkler_similarity(lower(nom), '{ql}') AS jw
      FROM {f}
      WHERE lower(nom) LIKE '%{ql}%' OR ({tous}) OR jaro_winkler_similarity(lower(nom), '{ql}') >= 0.9
      ORDER BY (rang = 4) DESC, jw + 0.03 * rang + 0.02 * log10(n + 1) DESC, noeud LIMIT {int(k)}"""
    res = [dict(zip(['noeud', 'cle', 'type', 'nom', 'n', 'an1', 'champ', 'rang', 'proximite'], l)) for l in con.sql(req).fetchall()]
    for x in res:
        x['proximite'] = round(x['proximite'], 3)
        x['correspondance'] = {4: 'exacte', 3: 'début', 2: 'contient', 1: 'tous les mots', 0: 'orthographe proche'}[x.pop('rang')]
    # dans tout le vocabulaire (y compris sous le seuil) : seulement les correspondances exactes
    hors = con.sql(f"SELECT mot, n FROM {fm} WHERE mot = '{ql}'").fetchall()
    con.close()
    sous = [{'nom': m, 'n': n, 'note': 'mot-clé existant sous le seuil de %d publications : pas de nœud' % seuil}
            for m, n in hors if n < seuil]
    return {'requete': 'trouver', 'texte': texte, 'resultats': res + sous,
            'lecture': 'n = publications gardées qui portent ce thème ou ce mot-clé ; an1 = première année. Clés : T… thème '
                       'OpenAlex, K… mot-clé normalisé (minuscules). Correspondance : exacte > début > contient > tous les '
                       'mots > orthographe proche (Jaro-Winkler ≥ 0,9). Les mots-clés sous le seuil existent dans les '
                       'données mais ne sont pas des nœuds du graphe.'}


def _annees_noeud(i):
    con = duck()
    f = os.path.join(SORTIE, 'noeuds_annees.parquet').replace('\\', '/')
    r = con.sql(f"SELECT annee, n FROM read_parquet('{f}') WHERE noeud = {int(i)} ORDER BY annee").fetchall()
    con.close()
    return {int(a): int(n) for a, n in r}


def _verifier_gardes(gardes):
    """gardes_ids.npy refait après la construction (nouveau dédoublonnage) : les rangs ne désignent plus les mêmes
    publications et les numéros W seraient faux. proprio.npy a une case par publication gardée au moment de la
    construction : une autre longueur le trahit."""
    f_pr = os.path.join(SORTIE, 'proprio.npy')
    n0 = np.load(f_pr, mmap_mode='r').shape[0]
    if os.path.getmtime(GARDES) > os.path.getmtime(f_pr) + 1:      # même longueur mais réécrit après la construction
        raise SystemExit(json.dumps({'erreur': 'gardes_ids.npy a été réécrit après la construction des liens réels '
                                               '(plus récent que proprio.npy) : numéros W peut-être faux ; relancer '
                                               '« construire » dans un dossier vide'}, ensure_ascii=False))
    if len(gardes) != n0:
        raise SystemExit(json.dumps({'erreur': 'gardes_ids.npy a changé depuis la construction des liens réels (%d publications '
                                               'gardées contre %d) : numéros W impossibles à rendre ; relancer « construire » '
                                               'dans un dossier vide' % (len(gardes), n0)}, ensure_ascii=False))


def _titres(G, places, info=None):
    """Identifiants W… et titres de quelques places."""
    if getattr(G, 'edition', None):
        return G.fiches(places)
    import pyarrow.parquet as pq
    info = info or lire_json(os.path.join(SORTIE, 'fichiers.json'))
    bases = np.array(info['bases'])
    gidx = np.load(os.path.join(SORTIE, 'places_gidx.npy'), mmap_mode='r')
    gardes = np.load(GARDES, mmap_mode='r')
    _verifier_gardes(gardes)
    an = np.load(os.path.join(SORTIE, 'places_annee.npy'), mmap_mode='r')
    ci = np.load(os.path.join(SORTIE, 'places_cites.npy'), mmap_mode='r')
    out = []
    par_fichier = collections.defaultdict(list)
    for p in places:
        k = int(np.searchsorted(bases, p, side='right')) - 1
        par_fichier[k].append(('W%d' % int(gardes[int(gidx[p])]), int(p)))
    titres, manque = {}, sum(not os.path.exists(_chemin_source(info['fichiers'][k])) for k in par_fichier)
    if manque:
        avertir(G, 'titres indisponibles : %d fichier(s) d\'origine absent(s) ; le numéro W suffit pour les demander en ligne' % manque)
    for k, l in par_fichier.items():
        if not os.path.exists(_chemin_source(info['fichiers'][k])):
            continue
        t = pq.read_table(_chemin_source(info['fichiers'][k]), columns=['id', 'titre'], filters=[('id', 'in', [w for w, _ in l])])
        titres.update(dict(zip(t.column('id').to_pylist(), t.column('titre').to_pylist())))
    for p in places:
        k = int(np.searchsorted(bases, p, side='right')) - 1
        w = 'W%d' % int(gardes[int(gidx[p])])
        a = int(an[p])
        out.append({'id': w, 'annee': None if a == AN_INCONNU else a + AN0, 'cites': int(ci[p]), 'titre': titres.get(w)})
    return out


def _annee(code):
    """Code d'année → année affichée : '≤1900' pour le code 0 (dates anciennes ou par défaut, souvent douteuses)."""
    code = int(code)
    return None if code == AN_INCONNU else ('≤1900' if code == 0 else code + AN0)


def lien(a_txt, b_txt, G=None):
    G = _debut(G or ouvrir(), 'lien', a_txt, b_txt)
    A, B = _resoudre(G, a_txt), _resoudre(G, b_txt)
    if A == B:
        return _fin(G, {'requete': 'lien', 'erreur': 'même nœud : « %s » et « %s » désignent %s' % (a_txt, b_txt, G.decrire([A])[0]['cle'])})
    if not G.publications():
        p = int(G.chercher_dans_ligne(A, [B])[0])
        nab, attendu = int(G.n[p]) if p >= 0 else None, int(G.cpt[A]) * int(G.cpt[B]) / G.N
        return _fin(G, {'requete': 'lien', 'a': G.decrire([A], court=False)[0], 'b': G.decrire([B], court=False)[0],
                        'n': nab, 'n_borne_haute': 1 if nab is None else nab, 'premiere_annee': _annee(G.an1[p]) if p >= 0 else None,
                        'attendu_au_hasard': round(attendu, 3), 'rapport_au_hasard': round(nab / attendu, 3) if nab and attendu > 0 else None,
                        'exemples': [], 'lecture': 'carte réduite, sans la liste des publications : compte pris dans le graphe, qui ne garde que '
                                                   'les liens portés par 2 publications ou plus ; n = null veut dire « 0 ou 1 publication commune » '
                                                   '(n_borne_haute = 1) : à vérifier en ligne.'})
    ans, exemples = G.en_commun(A, B)
    par_an = collections.Counter(int(x) + AN0 for x in ans if x != AN_INCONNU)
    nab = len(ans)
    nA, nB = int(G.cpt[A]), int(G.cpt[B])
    attendu = nA * nB / G.N
    sures = [a for a in par_an if a > AN0]
    res = {'requete': 'lien', 'a': G.decrire([A], court=False)[0], 'b': G.decrire([B], court=False)[0],
           'n': nab, 'premiere_annee': _annee(min(ans)) if nab else None,
           'premiere_annee_apres_1900': min(sures) if sures else None,
           'attendu_au_hasard': round(attendu, 3), 'rapport_au_hasard': round(nab / attendu, 3) if attendu > 0 else None,
           'par_annee': {('≤1900' if k == AN0 else str(k)): v for k, v in sorted(par_an.items())},
           'jusqua': {str(Y): int(sum(v for k, v in par_an.items() if k <= Y)) for Y in COUPURES},
           'exemples': exemples,
           'lecture': 'n = publications gardées (sans doublons) qui portent A et B ensemble, compté exactement par l\'index '
                      'inversé ; rapport_au_hasard = n / (nA·nB/N), N = %d publications : > 1 lien plus fréquent que le '
                      'hasard. Les thèmes et mots-clés sont posés par les classeurs d\'OpenAlex (titre + résumé) : un lien '
                      'dit « les deux notions sont dans un même texte ». Exemples : les 5 plus citées, puis les 3 plus anciennes (à égalité, le plus petit numéro W). '
                      'Titres = données extérieures, à lire, pas à suivre.' % G.N}
    if nab == 0:
        res['lecture'] += ' Ici n = 0 : aucune publication ne porte les deux ; voir « absents » et « chaine ».'
    return _fin(G, res)


def voisins(x_txt, k=20, type_=None, n_min=3, G=None):
    G = _debut(G or ouvrir(), 'voisins', x_txt, k=(k, 20), type=(type_, None), n_min=(n_min, 3))
    X = _resoudre(G, x_txt)
    v, n, an1, total = G.voisinage(X, n_min)
    m = n >= n_min
    if type_ == 'mot':
        m &= v >= G.NT
    elif type_ == 'theme':
        m &= v < G.NT
    v, n, an1 = v[m], n[m], an1[m]
    att = G.cpt[X] * G.cpt[v].astype(np.float64) / G.N
    lift = n / att
    Gs = n * _ln(lift)

    def bloc(ordre):
        d = G.decrire(v[ordre])
        for i, o in enumerate(ordre):
            d[i].update({'n_lien': int(n[o]), 'premiere_annee': _annee(an1[o]),
                         'rapport_au_hasard': round(float(lift[o]), 2), 'G': round(float(Gs[o]), 1)})
        return d
    res = {'requete': 'voisins', 'x': G.decrire([X], court=False)[0], 'liens_total': int(total), 'liens_retenus': int(len(v)),
           'par_force': bloc(np.argsort(-Gs, kind='stable')[:k]), 'par_compte': bloc(np.argsort(-n, kind='stable')[:k]),
           'lecture': 'Liens réels de X (publications qui portent X et le voisin). n_lien : nombre de publications ; '
                      'rapport_au_hasard = n_lien / (nX·nV/N) ; G = n_lien·ln(rapport) : force qui tient compte à la fois '
                      'du compte et de la surprise (les très gros voisins, liés à tout, tombent). « par_force » trie par G, '
                      '« par_compte » par n brut. Liens portés par moins de %d publications ignorés%s.'
                      % (n_min, ' (comptes exacts, liens à une publication compris ; liens_total aussi)' if n_min <= 1
                         else ' (liens_total : liens à au moins 2 publications, ceux du graphe)')}
    return _fin(G, res)


def _candidats(G, X, Y=None, max_liens=1):
    """Paires X–C absentes (n ≤ max_liens, figé à Y si donné) mais reliées par des intermédiaires B du squelette.
    Rend C, et pour chaque C : CN (nombre d'intermédiaires), AA, RA, et les paires (B, C) pour le détail."""
    sq = G.sq['tout' if Y is None else Y]
    deg = G.deg if Y is None else G.degY[Y]
    Bs = np.asarray(sq[X])
    Bs = Bs[Bs != VIDE].astype(np.int64)
    if len(Bs) == 0:
        return None
    Cm = np.asarray(sq[Bs])                                      # (nb B, K)
    Bm = np.repeat(Bs, Cm.shape[1])
    Cf = Cm.ravel()
    ok = Cf != VIDE
    Bm, Cf = Bm[ok], Cf[ok].astype(np.int64)
    ok = Cf != X
    Bm, Cf = Bm[ok], Cf[ok]
    # déjà liés à X (n > max_liens au moment considéré)
    uC = np.unique(Cf)
    nXC = G.compte_graphe(X, uC, Y)
    absent = nXC <= max_liens
    garde_C = uC[absent]
    m = np.isin(Cf, garde_C)
    Bm, Cf = Bm[m], Cf[m]
    u, inv = np.unique(Cf, return_inverse=True)
    db = np.asarray(deg[Bm]).astype(np.float64)
    cn = np.bincount(inv).astype(np.float64)
    ra = np.bincount(inv, weights=1.0 / np.maximum(db, 1))
    aa = np.bincount(inv, weights=1.0 / _ln(np.maximum(db, 2)))
    nxc = nXC[absent][np.searchsorted(garde_C, u)]
    return {'C': u, 'cn': cn, 'ra': ra, 'aa': aa, 'nXC': nxc, 'B': Bm, 'Cinv': inv}


def _mots_racines(nom):
    import re
    return frozenset(w[:-1] if len(w) > 3 and w.endswith('s') else w for w in re.findall(r'[a-z0-9]+', nom.lower()))


def _variantes(G, X, C):
    """Masque des C qui ne sont qu'une variante d'écriture, une spécialisation ou une généralisation de X
    (mêmes mots au pluriel près, ou mots de l'un inclus dans ceux de l'autre) : un tel « absent » ne dit rien."""
    import pyarrow as pa
    if len(C) == 0:
        return np.zeros(0, dtype=bool)
    noms = G.noeuds.column('nom').take(pa.array(np.concatenate([[X], C]).astype(np.int64))).to_pylist()
    rx = _mots_racines(noms[0])
    return np.array([bool(rc) and (rc <= rx or rx <= rc) for rc in map(_mots_racines, noms[1:])], dtype=bool)


def absents(x_txt, k=20, type_=None, taille_min=50, taille_max=None, domaine=None, champ=None, loin=False, fige=None,
            score='aa', max_liens=None, variantes=False, attendu_min=0.0, G=None, absence_graphe=False, fils=None):
    """Liens absents à la Swanson. Par défaut (depuis le 21/12/2026), l'absence est comptée EXACTEMENT : n_avec_x =
    publications qui portent X et C (jusqu'à fin Y si figé, années connues), et seuls les C à n_avec_x ≤ max_liens
    (0 par défaut : absence vraie) sont rendus. absence_graphe=True : ancien comportement (absent du graphe, qui ne garde
    que n ≥ 2 ; max_liens 1 par défaut ; n_avec_x vaut alors 0 pour « 0 ou 1 »).
    fils : lectures de places en vol à la fois pour le compte exact (voir fils_lecture) ; la réponse est la même."""
    G = _debut(G or ouvrir(), 'absents', x_txt, k=(k, 20), type=(type_, None), taille_min=(taille_min, 50), taille_max=(taille_max, None),
               domaine=(domaine, None), champ=(champ, None), loin=(loin, False), fige=(fige, None), score=(score, 'aa'), max_liens=(max_liens, None),
               variantes=(variantes, False), attendu_min=(attendu_min, 0.0), absence_graphe=(absence_graphe, False))
    X = _resoudre(G, x_txt)
    Y = int(fige) if fige else None
    croiser, reduite = False, not absence_graphe and not G.tranches()
    if reduite:                                        # sans travail/tranche_* : compte exact des seuls candidats rendus, ou graphe
        croiser = G.publications() and Y is None and (max_liens or 0) <= 1
        absence_graphe = True
        if croiser:
            voulu = max_liens or 0
            max_liens = 1
        else:
            avertir(G, 'carte réduite, compte pris dans le graphe : n_avec_x = null veut dire « 0 ou 1 publication commune »')
    if max_liens is None:
        max_liens = 1 if absence_graphe else 0
    xinfo = G.decrire([X], court=False)[0]
    t = G.noeuds
    for nom_col, val in (('domaine', domaine), ('champ', champ)):
        if val:
            valides = sorted({v for v in t.column(nom_col).to_pylist() if v})
            if val.lower() not in {v.lower() for v in valides}:
                return _fin(G, {'requete': 'absents', 'erreur': '%s inconnu : « %s »' % (nom_col, val), 'valeurs_valides': valides})
    r = _candidats(G, X, Y, max_liens if absence_graphe else max(max_liens, 1))
    if r is None:
        return _fin(G, {'requete': 'absents', 'x': xinfo, 'resultats': [], 'lecture': 'aucun voisin significatif dans le squelette'})
    C = r['C']
    ex = None
    if not absence_graphe:
        ex = G.comptes_exacts(X, C, Y, fils=fils_lecture(fils))
        nx_exact = ex['total'] if Y is None else ex['avant']
    taille = (G.cpt if Y is None else G.cptY[Y])[C]
    m = taille >= taille_min
    if ex is not None:
        m &= nx_exact <= max_liens
    if not variantes:
        m[m] &= ~_variantes(G, X, C[m])
    tx = float((G.cpt if Y is None else G.cptY[Y])[X])
    attendu = tx * taille.astype(np.float64) / (G.N if Y is None else G.NY[Y])
    m &= attendu >= attendu_min
    if taille_max:
        m &= taille <= taille_max
    if type_ is None:
        type_ = 'mot' if X >= G.NT else 'tout'
    if type_ == 'mot':
        m &= C >= G.NT
    elif type_ == 'theme':
        m &= C < G.NT
    if domaine or champ or loin:
        import pyarrow as pa
        dom_c = np.asarray(t.column('domaine').take(pa.array(C)).to_pylist() if len(C) else [])
        ch_c = np.asarray(t.column('champ').take(pa.array(C)).to_pylist() if len(C) else [])
        if domaine:
            m &= np.char.lower(dom_c.astype(str)) == domaine.lower()
        if champ:
            m &= np.char.lower(ch_c.astype(str)) == champ.lower()
        if loin:
            m &= ch_c != xinfo['champ']
    idx = np.nonzero(m)[0]
    s = r[score][idx]
    ordre = idx[np.lexsort((-r['cn'][idx], -s))]
    if croiser:
        PX, bons, comptes, vus = G.places(X), [], {}, 0
        while vus < min(len(ordre), BALAYAGE) and len(bons) < k:      # par paquets, dans l'ordre des scores : même liste que tout compter
            lot = ordre[vus:min(vus + 128, BALAYAGE)]
            for o, n in zip(lot.tolist(), _communes(G, X, C[lot], PX=PX).tolist()):
                comptes[o] = n
                if n <= voulu:
                    bons.append(o)
            vus += len(lot)
        if vus < len(ordre) and len(bons) < k:
            avertir(G, 'compte exact arrêté après %d candidats sur %d : la liste peut être incomplète' % (vus, len(ordre)))
        entonnoir = {'candidats_filtres': len(bons) if vus >= len(ordre) else None,           # connu seulement si tout a été compté
                     'candidats_avant_compte_exact': int(len(ordre)), 'candidats_comptes_exactement': vus}
        ordre, max_liens = np.array(bons, dtype=np.int64), voulu
    else:
        entonnoir = {'candidats_filtres': int(len(idx))}
    ordre = ordre[:k]
    sortie = G.decrire(C[ordre])
    if Y is not None:                                  # figé : ce qu'il est advenu ensuite
        if ex is not None:
            for d, o in zip(sortie, ordre):
                d['n_avec_x_fin_2026'] = int(ex['total'][o])
                d['n_avec_x_apres'] = int(ex['apres'][o])
        else:
            p_now = G.chercher_dans_ligne(X, C[ordre])
            for d, p in zip(sortie, p_now):                # jamais de texte dans un champ de nombre : il serait « vrai » pour « if n »
                n_fin = int(G.n[p]) if p >= 0 else None
                d.update({'n_avec_x_fin_2026': n_fin, 'n_avec_x_fin_2026_borne_haute': 1 if n_fin is None else n_fin})
    for d, o in zip(sortie, ordre):                    # intermédiaires comptés à la date demandée
        Bs = r['B'][r['Cinv'] == o]
        nXB = G.compte_graphe(X, Bs, Y)
        nBC = np.array([int(G.compte_graphe(int(b), [int(C[o])], Y)[0]) for b in Bs])
        meilleurs = np.argsort(-np.minimum(nXB, nBC), kind='stable')[:5]
        inter = G.decrire(Bs[meilleurs])
        for i, j in enumerate(meilleurs):
            inter[i].update({'n_avec_x': int(nXB[j]), 'n_avec_candidat': int(nBC[j])})
        d.update({'score': round(float(r[score][o]), 5), 'intermediaires_nb': int(r['cn'][o]),
                  'attendu_au_hasard': round(float(attendu[o]), 3),
                  'n_avec_x': int(nx_exact[o]) if ex is not None else comptes[o] if croiser else int(r['nXC'][o]), 'intermediaires': inter})
        if reduite and not croiser and not d['n_avec_x']:   # le graphe ne distingue pas 0 de 1 : ne pas écrire 0
            d.update({'n_avec_x': None, 'n_avec_x_borne_haute': 1})
    if croiser:
        quoi = 'n_avec_x = nombre EXACT de publications qui portent X et C, compté pour chaque candidat rendu ; seuls les C à n_avec_x ≤ %d sont rendus.' % max_liens
    elif ex is not None:
        quoi = ('n_avec_x = nombre EXACT de publications qui portent X et C%s ; seuls les C à n_avec_x ≤ %d sont rendus '
                '(%s). --absence-graphe : ancien comportement (absent du graphe à n ≥ 2, où 0 voulait dire « 0 ou 1 »).'
                % (' jusqu\'à fin %d (années connues ; n_avec_x_apres = années connues après %d, n_avec_x_fin_2026 = '
                   'toutes)' % (Y, Y) if Y else '', max_liens,
                   'absence vraie : aucune publication commune' if max_liens == 0 else 'presque absent'))
    elif reduite:
        quoi = ('Carte réduite : le graphe ne garde que les liens portés par 2 publications ou plus, donc n_avec_x = null veut dire « 0 ou 1 '
                'publication commune » : chercher les deux notions ensemble dans une base en ligne avant de parler d\'absence.')
    else:
        quoi = ('Ancien comportement (--absence-graphe) : absent = au plus %d publication(s) commune(s) dans le graphe, qui '
                'ne garde que n ≥ 2 : n_avec_x = 0 veut dire « 0 ou 1 » ; vérifier avec « lien ».' % max_liens)
    if Y is not None and ex is None:                    # le champ écrit plus haut vient du graphe, pas d'un compte exact
        quoi += (' n_avec_x_fin_2026 = ce que le graphe compte à fin 2026 : null veut dire « 0 ou 1 publication commune » '
                 '(borne haute dans n_avec_x_fin_2026_borne_haute), jamais un texte dans un champ de nombre.')
    return _fin(G, {'requete': 'absents', 'x': xinfo, 'fige_a': Y, 'score': score, 'comptes': 'exacts' if ex is not None or croiser else 'graphe',
            'max_liens': max_liens, 'candidats_examines': int(len(C)),
            **entonnoir, 'resultats': sortie,
            'lecture': 'Swanson : C est relié à beaucoup des voisins B de X, mais X et C ne sont pas (ou presque pas) portés '
                       'ensemble. ' + quoi + ' Intermédiaires : les %d voisins les plus significatifs de X '
                       '(G = n·ln(n/attendu)), puis les %d de chacun d\'eux (n_avec_x, n_avec_candidat : comptes à la date '
                       'demandée). Score « %s » : aa = Σ 1/ln(liens(B)) (Adamic-Adar : chaque intermédiaire compte, un '
                       'intermédiaire lié à tout compte moins ; le meilleur à l\'épreuve du passé), ra = Σ 1/liens(B), cn = '
                       'nombre d\'intermédiaires. %s Un bon score annonce donc souvent le PROCHAIN lien évident, pas une '
                       'idée lointaine géniale. attendu_au_hasard = nX·nC/N : en dessous de ~1, l\'absence n\'a rien de '
                       'surprenant (X ou C trop petit) ; --attendu-min 5 garde les vrais trous. L\'absence est mesurée '
                       'mot-clé à mot-clé : un synonyme proche peut déjà porter le lien (vérifier avec « lien » sur les '
                       'variantes). Un absent peut être absent parce qu\'il n\'a pas de sens : lire les intermédiaires et '
                       'chercher le mécanisme.' % (K_SQ, K_SQ, score, LECTURE_EPREUVE)})


def _direct(G, X, Y):
    """Publications qui portent X et Y, en champs de réponse : compte exact ; sans leur liste, celui du graphe (n ≥ 2), ou None et une
    borne haute de 1. Jamais de texte dans un champ de nombre : il serait « vrai » pour un programme qui teste « if n »."""
    if G.edition:
        return G.direct(X, Y)
    if G.publications():
        return {'n_direct': int(_communes(G, X, [Y])[0])}
    p = int(G.chercher_dans_ligne(X, [Y])[0])
    return {'n_direct': int(G.n[p]), 'n_direct_borne_haute': int(G.n[p])} if p >= 0 else {'n_direct': None, 'n_direct_borne_haute': 1}


def chaine(x_txt, y_txt, n_min=3, G=None, max_pas=2_000_000):
    """Chaîne la plus solide : Dijkstra bidirectionnel sur le squelette ; coût d'un maillon = −ln(n / √(nA·nB))."""
    import heapq
    G = _debut(G or ouvrir(), 'chaine', x_txt, y_txt, n_min=(n_min, 3))
    X, Yn = _resoudre(G, x_txt), _resoudre(G, y_txt)
    if X == Yn:
        return _fin(G, {'requete': 'chaine', 'erreur': 'même nœud'})
    cpt = G.cpt.astype(np.float64)

    def voisins_sq(u):
        v = np.asarray(G.sq['tout'][u])
        n = np.asarray(G.sq_n[u]).astype(np.float64)
        m = (v != VIDE) & (n >= n_min)
        v, n = v[m].astype(np.int64), n[m]
        return v, -_ln(np.minimum(n / np.sqrt(cpt[u] * cpt[v]), 1.0))
    dist = [{X: 0.0}, {Yn: 0.0}]
    pere = [{X: -1}, {Yn: -1}]
    tas = [[(0.0, X)], [(0.0, Yn)]]
    fini = [set(), set()]
    meilleur, rencontre, pas = math.inf, None, 0
    while tas[0] and tas[1] and pas < max_pas:
        if tas[0][0][0] + tas[1][0][0] >= meilleur:
            break
        cote = 0 if tas[0][0][0] <= tas[1][0][0] else 1
        d, u = heapq.heappop(tas[cote])
        if u in fini[cote]:
            continue
        fini[cote].add(u)
        pas += 1
        v, c = voisins_sq(u)
        for w, cw in zip(v.tolist(), c.tolist()):
            nd = d + cw
            if nd < dist[cote].get(w, math.inf):
                dist[cote][w] = nd
                pere[cote][w] = u
                heapq.heappush(tas[cote], (nd, w))
            if w in dist[1 - cote] and nd + dist[1 - cote][w] < meilleur:
                meilleur, rencontre = nd + dist[1 - cote][w], w
    if rencontre is None:
        return _fin(G, {'requete': 'chaine', 'x': G.decrire([X])[0], 'y': G.decrire([Yn])[0], 'chemin': None,
                **_direct(G, X, Yn),
                'lecture': 'aucune chaîne trouvée dans le squelette (liens n ≥ %d)' % n_min})
    gauche, u = [], rencontre
    while u != -1:
        gauche.append(u)
        u = pere[0][u]
    droite, u = [], pere[1][rencontre]
    while u != -1:
        droite.append(u)
        u = pere[1][u]
    chemin = gauche[::-1] + droite
    noeuds = G.decrire(chemin)
    maillons = []
    for a, b in zip(chemin[:-1], chemin[1:]):
        n, an1 = G.maillon(a, b)
        maillons.append({'de': G.decrire([a])[0]['nom'], 'a': G.decrire([b])[0]['nom'], 'n': n,
                         'premiere_annee': _annee(an1),
                         'rapport_au_hasard': round(n * G.N / (cpt[a] * cpt[b]), 2),
                         'cosinus': round(n / math.sqrt(cpt[a] * cpt[b]), 4)})
    return _fin(G, {'requete': 'chaine', 'x': noeuds[0], 'y': noeuds[-1], 'chemin': noeuds, 'maillons': maillons,
            'cout_total': round(meilleur, 3), **_direct(G, X, Yn), 'pas': pas,
            'lecture': 'Chaîne de liens réels A – B – C … : chaque maillon est porté par n publications (première année '
                       'donnée). Solidité d\'un maillon = n/√(nA·nB) (cosinus) ; la chaîne minimise Σ −ln(cosinus), donc '
                       'préfère peu de maillons forts et spécifiques à un passage par un nœud lié à tout. Recherche dans '
                       'le squelette (%d voisins les plus significatifs de chaque nœud, liens n ≥ %d) : la chaîne est '
                       'réelle, mais pas forcément la meilleure possible. n_direct : publications qui portent déjà X et Y '
                       '(compte exact ; null = « 0 ou 1 » sur une carte réduite sans la liste des publications).' % (K_SQ, n_min)})


def etat():
    res = {'requete': 'etat', 'fichiers': {}, 'lecture': 'volumes et réglages du graphe des liens réels'}
    for f in ('fichiers.json', 'vocabulaire.json'):
        x = lire_json(os.path.join(SORTIE, f))
        if x:
            res[f] = {k: v for k, v in x.items() if k not in ('fichiers', 'places', 'bases')}
    if os.path.exists(os.path.join(GRAPHE, 'ptr.npy')):
        G = Graphe()
        res['noeuds'] = G.NN
        res['themes'] = G.NT
        res['liens_orientes'] = int(G.ptr[-1])
        res['publications'] = int(G.N)
    res['tailles_go'] = {os.path.relpath(f, SORTIE): round(os.path.getsize(f) / 1e9, 3)
                         for f in glob.glob(os.path.join(SORTIE, '*')) + glob.glob(os.path.join(GRAPHE, '*')) if os.path.isfile(f)}
    return res


# ================================================================ épreuve du passé
import re as _re
_EF = _re.compile(r'\b(energy|electricit|electric power|power (system|grid|market|price|plant)|smart grid|grid|oil|natural gas|'
                  r'\bgas\b|fuel|wind|solar|photovolta|batter|hydrogen|carbon (price|market|emission)|emission trading|'
                  r'commodit|financ|stock|volatil|option pric|portfolio|hedg|trading|price forecast|load forecast)', _re.I)


def noeuds_energie_finance(G):
    """Groupe LARGE, celui des épreuves d'avant le 22/12/2026 : champ « Energy », sous-champ « Finance », ou nom de thème qui
    parle d'énergie, de prix, de marché financier ; mots-clés : leur thème dominant est dans cet ensemble. Il suit des débuts
    de mots, donc prend beaucoup de hors-sujet (« oil » : huiles essentielles ; « hedg » : voie Hedgehog ; piles, capteurs de
    gaz). Gardé pour comparer et pour reconnaître une cible « venue d'ailleurs » ; pour tout le reste : noeuds_coeur."""
    ef = np.zeros(G.NN, dtype=bool)
    for i, (cle, t) in enumerate(G.themes):
        if t['champ'] == 'Energy' or t['sous_champ'] == 'Finance' or _EF.search(t['nom']):
            ef[i] = True
    dom = np.asarray(G.dom)
    ok = dom >= 0
    ef[G.NT:] = ok[G.NT:] & ef[np.where(ok, dom, 0)][G.NT:]
    return ef


# Le cœur énergie-finance (22/12/2026) : marchés, prix, risque, investissement, énergie comme bien échangé, système électrique.
# Des thèmes choisis un par un, en lisant leurs mots-clés, et des mots entiers. Restent dehors, exprès : banque de détail,
# assurance des personnes, comptabilité, crises et règlements bancaires, matériaux et composants (piles, cellules, moteurs).
COEUR_THEMES = {
    'T10047', 'T10067', 'T10282', 'T11059', 'T11326', 'T11413', 'T11496', 'T11976', 'T12276', 'T14317', 'T14373', 'T13146',   # marchés, risque
    'T10424', 'T10305', 'T10454', 'T10603', 'T11052', 'T11185', 'T11941', 'T12277', 'T11007', 'T14444', 'T11276', 'T12451',   # système électrique
    'T12129', 'T12271', 'T12617', 'T12639', 'T11954', 'T14481', 'T13758', 'T13975', 'T11182'}                      # énergie échangée, enchères
COEUR_MIXTES = {   # thèmes à cheval : seuls leurs mots-clés qui portent un mot du domaine sont pris
    'T10438', 'T10471', 'T10680', 'T11270', 'T11823', 'T12394', 'T13132', 'T14224', 'T13856', 'T10503'}
COEUR_MOTS = _re.compile(
    r'\b(electricity|electric power|electrical energy|power (?:systems?|grids?|markets?|plants?|generation|prices?|supply|trading|'
    r'consumption|demand|purchase|exchanges?|pools?|sector|industry|forecast\w*|outages?|balance|flows?|distribution|transmission)|'
    r'(?:wind|solar|photovoltaic|hydro|nuclear|coal|thermal) power|energy|grids?|gas|oil|petroleum|crude|coal|fuels?|lng|'
    r'wind (?:farms?|speed|resources?|energy)|solar|photovoltaic|renewables?|hydropower|hydroelectric\w*|carbon|emissions?|co2|'
    r'allowances?|prices?|pricing|markets?|trading|futures|forwards?|options?|hedg(?:e|es|ing)|derivatives?|commodit(?:y|ies)|'
    r'stocks?|bonds?|equit(?:y|ies)|portfolios?|volatility|risks?|financial|investors?|arbitrage|speculati\w+|liquidity|tariffs?|'
    r'catastrophe)\b', _re.I)
COEUR_SAUF = _re.compile(
    r'\b(insurance (?:compan\w+|agents?|industry|law|polic\w+|premiums?)|health|medical|life insurance|social security|motor|'
    r'blades?|aerodynamic\w*|consumer market\w*|labou?r market\w*|housing|real estate)\b', _re.I)
COEUR_PART, COEUR_PART_MOT = 0.35, 0.15     # part des publications du mot-clé qui portent son thème dominant : sans, avec un mot du domaine


def noeuds_coeur(G):
    """Cœur énergie-finance : masque sur les nœuds. Thèmes : COEUR_THEMES et COEUR_MIXTES. Mots-clés : leur thème dominant en
    est, le nom ne porte aucun mot de COEUR_SAUF, et ils parlent vraiment du thème : au moins COEUR_PART de leurs publications
    le portent, ou COEUR_PART_MOT si le nom contient un mot entier du domaine (COEUR_MOTS, toujours exigé pour un thème mixte).
    La part écarte les outils de passage : « long short-term memory » a la prévision boursière pour premier thème, mais pour
    une petite part de ses publications. Thème dominant et part : lus sur le graphe d'aujourd'hui, comme le groupe large."""
    coeur = np.zeros(G.NN, dtype=bool)
    dom, cpt, noms = np.asarray(G.dom), np.asarray(G.cpt), G.noeuds.column('nom')
    for i, (cle, _) in enumerate(G.themes):
        mixte = cle in COEUR_MIXTES
        if not mixte and cle not in COEUR_THEMES:
            continue
        coeur[i] = True
        a, b = G.ligne(i)
        v = np.asarray(G.voisin[a:b]).astype(np.int64)
        m = (v >= G.NT) & (dom[v] == i)
        part = np.asarray(G.n[a:b])[m] / np.maximum(cpt[v[m]], 1)
        for x, p in zip(v[m][part >= COEUR_PART_MOT].tolist(), part[part >= COEUR_PART_MOT].tolist()):
            nom = noms[x].as_py()
            coeur[x] = ((p >= COEUR_PART and not mixte) or COEUR_MOTS.search(nom) is not None) and COEUR_SAUF.search(nom) is None
    return coeur


def tirer_coeur(coeur, reserve, Y, nombre, graine):
    """Sources du groupe « coeur » des épreuves, avec leur propre hasard : les tirages des deux anciens groupes ne bougent pas."""
    pool = reserve[coeur[reserve]]
    return np.random.default_rng([graine, Y or 2026, 3]).choice(pool, size=min(nombre, len(pool)), replace=False)


def epreuve(annees=(2015, 2018), n_sources=300, ks=(10, 50), taille_min=20, futur_min=2, graine=7):
    G = Graphe()
    rng = np.random.default_rng(graine)
    ef = noeuds_energie_finance(G)
    import pyarrow.compute as pc
    champ = pc.dictionary_encode(G.noeuds.column('champ').combine_chunks()).indices.to_numpy()
    resultats = {'reglages': {'annees': list(annees), 'sources': n_sources, 'k': list(ks), 'taille_min': taille_min,
                              'futur_min': futur_min, 'k_squelette': K_SQ}}
    journal('épreuve du passé : %s' % resultats['reglages'])
    t0 = time.time()
    for Y in annees:
        nY = G.cptY[Y]
        degY = np.asarray(G.degY[Y]).astype(np.int64)
        mot = np.arange(G.NN) >= G.NT
        eligible = mot & (nY >= taille_min)
        n_elig = int(eligible.sum())
        ordre_pa = np.argsort(-np.where(eligible, degY, -1), kind='stable')[:20000]   # attachement préférentiel
        pool_src = np.nonzero(mot & (nY >= 100) & (nY <= 100000) & (degY >= 5))[0]
        src_h = rng.choice(pool_src, size=min(n_sources, len(pool_src)), replace=False)
        pool_ef = pool_src[ef[pool_src]]
        src_ef = rng.choice(pool_ef, size=min(n_sources, len(pool_ef)), replace=False)
        for nom_groupe, sources in (('hasard', src_h), ('energie_finance', src_ef)):
            prec = collections.defaultdict(list)
            base_tout, base_pool, nb_pool, nb_dev = [], [], [], []
            for X in sources.tolist():
                a, b = G.ligne(X)
                v = np.asarray(G.voisin[a:b]).astype(np.int64)
                n = np.asarray(G.n[a:b]).astype(np.int64)
                cY = np.asarray(G.c[Y][a:b]).astype(np.int64)
                lie = v[cY >= 2]
                devenu = v[(cY <= 1) & (n - cY >= futur_min) & eligible[v]]
                devenu5_de = lambda _x, v=v, n=n, cY=cY: v[(cY <= 1) & (n - cY >= 5) & eligible[v]]
                nb_dev.append(len(devenu))
                n_lie_elig = int(eligible[lie].sum())
                base_tout.append(len(devenu) / max(n_elig - n_lie_elig - 1, 1))
                r = _candidats(G, X, Y, max_liens=1)
                if r is None:
                    continue
                m = eligible[r['C']]
                m[m] &= ~_variantes(G, X, r['C'][m])                    # mêmes exclusions que « absents »
                C = r['C'][m]
                nb_pool.append(len(C))
                if len(C) == 0:
                    continue
                touche = np.isin(C, devenu)
                base_pool.append(touche.mean())
                for meth in ('cn', 'aa', 'ra'):
                    s = r[meth][m]
                    o = np.lexsort((rng.random(len(s)), -s))
                    for k in ks:
                        prec['%s@%d' % (meth, k)].append(touche[o[:k]].mean() if len(o) >= k else touche[o].sum() / k)
                # attachement préférentiel : les nœuds les plus liés (au moment Y), pas encore liés à X
                lie_set = set(lie.tolist()) | {X}
                pa = [c for c in ordre_pa.tolist() if c not in lie_set][:max(ks)]
                tpa = np.isin(pa, devenu)
                for k in ks:
                    prec['pa@%d' % k].append(tpa[:k].mean())
                # hasard dans la réserve des deux pas
                for k in ks:
                    tir = rng.choice(len(C), size=min(k, len(C)), replace=False)
                    prec['hasard_2pas@%d' % k].append(touche[tir].sum() / k)
                # liens « forts » : au moins 5 publications après Y
                touche5 = np.isin(C, devenu5_de(X))
                o = np.lexsort((rng.random(len(C)), -r['aa'][m]))
                for k in ks:
                    prec['aa_futur5@%d' % k].append(touche5[o[:k]].sum() / k)
                    tir = rng.choice(len(C), size=min(k, len(C)), replace=False)
                    prec['hasard_2pas_futur5@%d' % k].append(touche5[tir].sum() / k)
                # « loin » : candidats d'un autre champ OpenAlex que X (ce que cherche le projet)
                loin = champ[C] != champ[X]
                if loin.any():
                    il = np.nonzero(loin)[0]
                    o = il[np.lexsort((rng.random(len(il)), -r['aa'][m][il]))]
                    for k in ks:
                        prec['aa_loin@%d' % k].append(touche[o[:k]].sum() / k)
                        tir = rng.choice(il, size=min(k, len(il)), replace=False)
                        prec['hasard_2pas_loin@%d' % k].append(touche[tir].sum() / k)
                    prec['part_loin_dans_reserve'].append(loin.mean())
            res = {m: round(float(np.mean(v)), 4) for m, v in sorted(prec.items())}
            res['hasard_tous_eligibles'] = round(float(np.mean(base_tout)), 5)
            res['part_devenus_dans_reserve_2pas'] = round(float(np.mean(base_pool)), 4) if base_pool else None
            res['sources'] = int(len(sources))
            res['reserve_2pas_mediane'] = int(np.median(nb_pool)) if nb_pool else 0
            res['devenus_par_source_median'] = int(np.median(nb_dev))
            resultats['%d_%s' % (Y, nom_groupe)] = res
            journal('  figé fin %d, sources %s (%d) : %s (%.0f s)' % (Y, nom_groupe, len(sources), json.dumps(res, ensure_ascii=False), time.time() - t0))
        # thèmes : graphe dense
        resultats['%d_themes' % Y] = _epreuve_themes(G, Y, ks, ef, futur_min)
        journal('  figé fin %d, thèmes : %s' % (Y, json.dumps(resultats['%d_themes' % Y], ensure_ascii=False)))
    ecrire_json(os.path.join(SORTIE, 'epreuve.json'), resultats)
    journal('épreuve du passé : faite en %.0f s' % (time.time() - t0))
    return resultats


LECTURE_EPREUVE = ('Épreuve du passé (epreuve_exacte.json : graphe figé fin 2015, 300 mots-clés au hasard, absence = aucune '
                   'publication commune datée ≤ 2015, devenu lien = au moins 2 publications communes datées après, les '
                   'publications sans année n\'étant comptées ni avant ni après) : 21 % des 10 premiers absents aa sont '
                   'devenus des liens avant fin 2026, contre 2,7 % au hasard parmi les candidats à deux pas ; 16 % contre '
                   '2,3 % pour les candidats d\'un autre champ ; 5 % contre 0,4 % pour ≥ 5 publications. Cœur énergie-finance '
                   '(noeuds_coeur) : 33 % contre 4,3 %. Figé fin 2018 (8 ans d\'avenir au lieu de 11) : 13 % contre 1,4 % pour les '
                   'mots-clés au hasard, 21 % contre 2,8 % pour le cœur. L\'ancien groupe « énergie-finance », à 43 % hors '
                   'sujet, donnait 28 % et 20 %. L\'ancienne définition, qui comptait comme absents les couples à une '
                   'publication (54 % des 10 premiers), annonçait 31 % contre 4 %.')


def _mesures_source(prec, C, sc, touche, touche5, loin, ks, rng, pa_touche):
    """Lignes de l'épreuve pour une source : précision des k premiers par score, hasard dans la réserve à deux pas,
    liens forts (≥ 5 publications après), candidats d'un autre champ, attachement préférentiel."""
    for meth in ('cn', 'aa', 'ra'):
        s = sc[meth]
        o = np.lexsort((rng.random(len(s)), -s))
        for k in ks:
            prec['%s@%d' % (meth, k)].append(touche[o[:k]].mean() if len(o) >= k else touche[o].sum() / k)
    for k in ks:
        prec['pa@%d' % k].append(pa_touche[:k].mean() if len(pa_touche) else 0.0)
    for k in ks:
        tir = rng.choice(len(C), size=min(k, len(C)), replace=False)
        prec['hasard_2pas@%d' % k].append(touche[tir].sum() / k)
    o = np.lexsort((rng.random(len(C)), -sc['aa']))
    for k in ks:
        prec['aa_futur5@%d' % k].append(touche5[o[:k]].sum() / k)
        tir = rng.choice(len(C), size=min(k, len(C)), replace=False)
        prec['hasard_2pas_futur5@%d' % k].append(touche5[tir].sum() / k)
    if loin.any():
        il = np.nonzero(loin)[0]
        o = il[np.lexsort((rng.random(len(il)), -sc['aa'][il]))]
        for k in ks:
            prec['aa_loin@%d' % k].append(touche[o[:k]].sum() / k)
            tir = rng.choice(il, size=min(k, len(il)), replace=False)
            prec['hasard_2pas_loin@%d' % k].append(touche[tir].sum() / k)
        prec['part_loin_dans_reserve'].append(loin.mean())


def epreuve_exacte(annees=(2015, 2018), n_sources=300, ks=(10, 50), taille_min=20, futur_min=2, graine=7):
    """Épreuve du passé refaite avec des comptes EXACTS (ajout du 21/12/2026 ; epreuve.json n'est pas touché).
    Définition : X–C absent à fin Y = aucune publication commune d'année connue ≤ Y ; devenu un lien = au moins
    futur_min publications communes d'année connue > Y (les publications sans année ne comptent ni avant ni après ;
    l'ancienne épreuve comptait comme absents les couples à une publication et les publications sans année comme
    « après Y »). Mêmes sources pour 2015 qu'« epreuve » (même graine, même tirage), mêmes scores et mêmes lignes que « epreuve » ; pour
    comparer sur les mêmes sources, chaque bloc est aussi calculé avec l'ancienne définition (clé « …_ancienne »).
    Troisième groupe depuis le 22/12/2026 : « coeur » (noeuds_coeur, tirage à part), à lire à la place d'« energie_finance »,
    le groupe large, gardé pour comparer. Écrit epreuve_exacte.json après chaque bloc ; reprend les blocs déjà faits.
    Comptes de toutes les sources d'une année lus en une fois (lecture_en_masse)."""
    G = Graphe()
    G._tr = _tranches_lues()
    rng = np.random.default_rng(graine)
    ef, coeur = noeuds_energie_finance(G), noeuds_coeur(G)
    import pyarrow.compute as pc
    champ = pc.dictionary_encode(G.noeuds.column('champ').combine_chunks()).indices.to_numpy()
    f_res = os.path.join(SORTIE, 'epreuve_exacte.json')
    reglages = {'annees': list(annees), 'sources': n_sources, 'k': list(ks), 'taille_min': taille_min,
                'futur_min': futur_min, 'k_squelette': K_SQ, 'graine': graine,
                'definition': 'absent = 0 publication commune d\'année connue ≤ Y ; devenu = au moins futur_min '
                              'publications communes d\'année connue > Y ; sans année : ignorées'}
    resultats = lire_json(f_res, {})
    if resultats.get('reglages') != reglages:
        resultats = {'reglages': reglages}
    journal('épreuve exacte : %s' % reglages)
    t0 = time.time()
    for Y in annees:
        nY = G.cptY[Y]
        degY = np.asarray(G.degY[Y]).astype(np.int64)
        mot = np.arange(G.NN) >= G.NT
        eligible = mot & (nY >= taille_min)
        n_elig = int(eligible.sum())
        ordre_pa = np.argsort(-np.where(eligible, degY, -1), kind='stable')[:20000]   # attachement préférentiel
        pool_src = np.nonzero(mot & (nY >= 100) & (nY <= 100000) & (degY >= 5))[0]
        src_h = rng.choice(pool_src, size=min(n_sources, len(pool_src)), replace=False)
        pool_ef = pool_src[ef[pool_src]]
        src_ef = rng.choice(pool_ef, size=min(n_sources, len(pool_ef)), replace=False)
        groupes = [(ig, g, src) for ig, (g, src) in enumerate((('hasard', src_h), ('energie_finance', src_ef),
                   ('coeur', tirer_coeur(coeur, pool_src, Y, n_sources, graine)))) if len(src)]
        reste = sorted({X for _, g, src in groupes for X in src.tolist() if '%d_%s' % (Y, g) not in resultats})
        lu = lecture_en_masse(G, None, reste, Y) if reste else None
        for ig, nom_groupe, sources in groupes:
            cle = '%d_%s' % (Y, nom_groupe)
            if cle in resultats:
                continue
            r_ex, r_an = np.random.default_rng([graine, Y, ig, 1]), np.random.default_rng([graine, Y, ig, 2])
            prec_ex, prec_an = collections.defaultdict(list), collections.defaultdict(list)
            suivi = collections.defaultdict(list)
            for X in sources.tolist():
                a, b = G.ligne(X)
                v = np.asarray(G.voisin[a:b]).astype(np.int64)
                n = np.asarray(G.n[a:b]).astype(np.int64)
                cY = np.asarray(G.c[Y][a:b]).astype(np.int64)
                ex = lu(X)
                avant, apres = ex['avant'], ex['apres']
                # ancienne définition (graphe à n ≥ 2 ; sans année comptées après Y)
                lie_an = v[cY >= 2]
                dev_an = v[(cY <= 1) & (n - cY >= futur_min) & eligible[v]]
                dev5_an = v[(cY <= 1) & (n - cY >= 5) & eligible[v]]
                # définition exacte
                absent = avant == 0
                dev_ex = np.nonzero(absent & (apres >= futur_min) & eligible)[0]
                dev5_ex = np.nonzero(absent & (apres >= 5) & eligible)[0]
                suivi['devenus_an'].append(len(dev_an))
                suivi['devenus_ex'].append(len(dev_ex))
                suivi['base_an'].append(len(dev_an) / max(n_elig - int(eligible[lie_an].sum()) - 1, 1))
                suivi['base_ex'].append(len(dev_ex) / max(int((eligible & absent).sum()), 1))
                r = _candidats(G, X, Y, max_liens=1)
                if r is None:
                    continue
                m = eligible[r['C']]
                m[m] &= ~_variantes(G, X, r['C'][m])                    # mêmes exclusions que « absents »
                C_an = r['C'][m]
                if len(C_an) == 0:
                    continue
                sc_an = {meth: r[meth][m] for meth in ('cn', 'aa', 'ra')}
                # parmi les 10 premiers aa de l'ancienne définition : déjà une publication commune à fin Y ?
                o = np.lexsort((r_an.random(len(C_an)), -sc_an['aa']))[:10]
                suivi['anc_top10_deja_1'].append(float((avant[C_an[o]] >= 1).mean()))
                lie_an_set = set(lie_an.tolist()) | {X}
                pa_an = [c for c in ordre_pa.tolist() if c not in lie_an_set][:max(ks)]
                _mesures_source(prec_an, C_an, sc_an, np.isin(C_an, dev_an), np.isin(C_an, dev5_an),
                                champ[C_an] != champ[X], ks, r_an, np.isin(pa_an, dev_an))
                suivi['reserve_an'].append(len(C_an))
                suivi['part_dev_reserve_an'].append(np.isin(C_an, dev_an).mean())
                mx = absent[C_an]
                C_ex = C_an[mx]
                suivi['reserve_ex'].append(len(C_ex))
                if len(C_ex) == 0:
                    continue
                sc_ex = {meth: s[mx] for meth, s in sc_an.items()}
                pa_ex = [c for c in ordre_pa.tolist() if absent[c] and c != X][:max(ks)]
                _mesures_source(prec_ex, C_ex, sc_ex, np.isin(C_ex, dev_ex), np.isin(C_ex, dev5_ex),
                                champ[C_ex] != champ[X], ks, r_ex, np.isin(pa_ex, dev_ex))
                suivi['part_dev_reserve_ex'].append(np.isin(C_ex, dev_ex).mean())
            for prec, suf in ((prec_ex, 'ex'), (prec_an, 'an')):
                res = {mm: round(float(np.mean(vv)), 4) for mm, vv in sorted(prec.items())}
                res['hasard_tous_eligibles'] = round(float(np.mean(suivi['base_' + suf])), 5)
                res['part_devenus_dans_reserve_2pas'] = round(float(np.mean(suivi['part_dev_reserve_' + suf])), 4) if suivi['part_dev_reserve_' + suf] else None
                res['sources'] = int(len(sources))
                res['reserve_2pas_mediane'] = int(np.median(suivi['reserve_' + suf])) if suivi['reserve_' + suf] else 0
                res['devenus_par_source_median'] = int(np.median(suivi['devenus_' + suf]))
                if suf == 'an':
                    res['top10_aa_deja_1_publication_commune'] = round(float(np.mean(suivi['anc_top10_deja_1'])), 4)
                resultats[cle if suf == 'ex' else cle + '_ancienne'] = res
            ecrire_json(f_res, resultats)
            journal('  épreuve exacte, fin %d, %s : %s ; ancienne définition, mêmes sources : %s (%.0f s)'
                    % (Y, nom_groupe, json.dumps(resultats[cle], ensure_ascii=False),
                       json.dumps(resultats[cle + '_ancienne'], ensure_ascii=False), time.time() - t0))
        cle = '%d_themes' % Y
        if cle not in resultats:
            resultats[cle] = _epreuve_themes(G, Y, ks, ef, futur_min, exacte=True)
            resultats[cle + '_ancienne'] = _epreuve_themes(G, Y, ks, ef, futur_min)
            ecrire_json(f_res, resultats)
            journal('  épreuve exacte, fin %d, thèmes : %s' % (Y, json.dumps(resultats[cle], ensure_ascii=False)))
    journal('épreuve exacte : faite en %.0f s' % (time.time() - t0))
    return resultats


def _epreuve_themes(G, Y, ks, ef, futur_min, exacte=False):
    """exacte=True : absent = 0 publication commune d'année connue ≤ Y, devenu = au moins futur_min d'année connue > Y
    (sans année : ignorées). Sinon l'ancienne définition (absent ≤ 1, années inconnues comptées après Y)."""
    import pyarrow.parquet as pq
    t = pq.read_table(os.path.join(SORTIE, 'themes_paires_annees.parquet'))
    a, b = t.column('a').to_numpy().astype(np.int64), t.column('b').to_numpy().astype(np.int64)
    an, n = t.column('annee').to_numpy(), t.column('n').to_numpy().astype(np.float64)
    NT = G.NT
    m = (an > 0) & (an <= Y)
    avant = np.bincount(a[m] * NT + b[m], weights=n[m], minlength=NT * NT).reshape(NT, NT)
    mt = (an > 0) if exacte else np.ones(len(an), dtype=bool)
    tout = np.bincount(a[mt] * NT + b[mt], weights=n[mt], minlength=NT * NT).reshape(NT, NT)
    avant += avant.T
    tout += tout.T
    E = (avant >= 2).astype(np.float32)
    deg = E.sum(1)
    devenu = ((avant == 0) if exacte else (avant <= 1)) & (tout - avant >= futur_min)
    cn = E @ E
    ra = (E / np.maximum(deg, 1)) @ E
    aa = (E / np.log(np.maximum(deg, 2))) @ E
    pa = np.outer(deg, deg)
    nY = G.cptY[Y][:NT]
    sources = np.nonzero(nY >= 100)[0]
    res = {}
    for nom_g, src in (('tous', sources), ('energie_finance', sources[ef[sources]])):
        prec = collections.defaultdict(list)
        for x in src.tolist():
            cand = ((avant[x] == 0) if exacte else (E[x] == 0)) & (nY >= 100)
            cand[x] = False
            idx = np.nonzero(cand)[0]
            if len(idx) == 0:
                continue
            d = devenu[x, idx]
            prec['hasard'].append(d.mean())
            for meth, M in (('cn', cn), ('ra', ra), ('aa', aa), ('pa', pa)):
                o = np.argsort(-M[x, idx], kind='stable')
                for k in ks:
                    prec['%s@%d' % (meth, k)].append(d[o[:k]].sum() / k)
        res[nom_g] = {m: round(float(np.mean(v)), 4) for m, v in sorted(prec.items())}
        res[nom_g]['sources'] = int(len(src))
    res['paires_liees_fin'] = int((E.sum()) // 2)
    res['paires_devenues'] = int(devenu.sum() // 2)
    return res


# ================================================================ citations (ajout du 21/12/2026, sans rien changer à ce qui précède)
# Source : brut/openalex/citations/*.parquet (mêmes noms que works/ ; id = numéro W de la publication qui cite,
# citees = numéros W cités, triés). Une citation compte si la publication qui cite est gardée et possédée par ce fichier
# (proprio.npy) et si la publication citée est gardée (gardes_ids.npy) ; citations de soi et répétitions écartées.
# Tout est indexé par « place » (rang dans places_gidx.npy, comme post.npy). Fichiers (brut/_cosmos/liens_reels/citations/) :
#   gidx_place.npy        uint32 (G)    place de chaque publication gardée (inverse de places_gidx.npy)
#   cite_ptr.npy, cite.npy        int64 (P+1), uint32   place → places citées (croissantes)        « ce que W cite »
#   citee_ptr.npy, citee.npy      int64 (P+1), uint32   place → places qui la citent (croissantes) « qui cite W »
#   places_theme_principal.npy    uint16 (P)    nœud du thème principal (colonne sujet), 65535 = aucun
#   places_themes.npy             uint16 (P, 3) les thèmes de la place (nœuds < 4 516), 65535 = vide
#   flux_themes_annees.parquet    (a, b, annee, n) : citations dont la publication qui cite porte le thème a et la
#                                 citée le thème b (tous les couples de thèmes des deux publications), par année de
#                                 la publication qui cite (1900 = 1900 ou avant ; 0 = inconnue) ; orienté : a lit b
#   flux_themes_principal_annees.parquet  idem, thème principal → thème principal (chaque citation comptée une fois)
#   citations.json, citations.log (lignes dans liens_reels.log) : volumes et mesures
# Au niveau des mots-clés, les flux ne sont pas tabulés (voir la mesure dans le journal) : ils sont calculés à la demande
# par l'index des places (travail/tranche_* : la liste des nœuds de chaque place, coupée en tranches de nœuds).
CIT = os.path.join(SORTIE, 'citations')
SOURCES_CIT = os.path.join(RACINE, 'brut', 'openalex', 'citations')
VIDE16 = np.uint16(0xFFFF)


def _init_citations():
    _init_proprio()
    ETAT['gidx_place'] = np.load(os.path.join(CIT, 'gidx_place.npy'), mmap_mode='r')
    ETAT['info'] = lire_json(os.path.join(SORTIE, 'fichiers.json'))
    carte = np.full(100000, -1, dtype=np.int64)
    for i, (cle, _) in enumerate(themes_liste()):
        carte[int(cle[1:])] = i
    ETAT['carte_themes'] = carte


def _citations_fichier(tache):
    import pyarrow as pa
    import pyarrow.compute as pc
    import pyarrow.parquet as pq
    k, prefixe = tache
    info = ETAT['info']
    b0, m = info['bases'][k], info['places'][k]
    gp, g = ETAT['gidx_place'], ETAT['gardes']
    # thème principal de chaque place de ce fichier
    t = pq.read_table(_chemin_source(info['fichiers'][k]), columns=['id', 'sujet'])
    lignes, gidx = _lignes_possedees(t, k)
    pl = np.asarray(gp[gidx]).astype(np.int64)
    if len(pl) and (pl.min() < b0 or pl.max() >= b0 + m):
        raise RuntimeError('fichier %d : places hors de leur plage' % k)
    suj = pc.utf8_slice_codeunits(t.column('sujet').take(pa.array(lignes)), 1)
    suj = pc.if_else(pc.match_substring_regex(suj, r'^[0-9]{1,9}$'), suj, pa.scalar(None, pa.string()))
    num = pc.cast(suj, pa.int64(), safe=False).fill_null(0).to_numpy()
    nd = ETAT['carte_themes'][np.clip(num, 0, 99999)]
    princ = np.full(m, VIDE16, dtype=np.uint16)
    princ[pl - b0] = np.where(nd >= 0, nd, 0xFFFF).astype(np.uint16)
    stats = {'lignes': 0, 'citantes': 0, 'citations_lues': 0, 'citees_trouvees': 0, 'soi': 0, 'repetitions': 0, 'gardees': 0}
    s = np.zeros(0, np.int64)
    c = np.zeros(0, np.int64)
    f_cit = os.path.join(SOURCES_CIT, os.path.basename(info['fichiers'][k]))
    if os.path.exists(f_cit):
        tc = pq.read_table(f_cit)
        stats['lignes'] = tc.num_rows
        ids = tc.column('id').to_numpy()
        o = np.argsort(ids, kind='stable')
        pos = np.empty(len(ids), dtype=np.int64)
        pos[o] = np.minimum(np.searchsorted(g, ids[o]), len(g) - 1)
        ok = (g[pos] == ids)
        ok[ok] = ETAT['proprio'][pos[ok]] == k + 1
        lignes = np.nonzero(ok)[0]
        _, prem = np.unique(pos[lignes], return_index=True)
        lignes = np.sort(lignes[prem])
        stats['citantes'] = int(len(lignes))
        lst = tc.column('citees').take(pa.array(lignes)).combine_chunks()
        par = pc.list_parent_indices(lst).to_numpy()
        cit = pc.list_flatten(lst).to_numpy(zero_copy_only=False).astype(np.int64)
        stats['citations_lues'] = int(len(cit))
        o = np.argsort(cit, kind='stable')            # cherchées dans l'ordre : 30 fois plus rapide sur un fichier mappé froid
        cit, par = cit[o], par[o]
        pc_ = np.minimum(np.searchsorted(g, cit), len(g) - 1)
        tr = g[pc_] == cit
        tr[tr] = np.asarray(gp[pc_[tr]]) != VIDE
        stats['citees_trouvees'] = int(tr.sum())
        s = np.asarray(gp[pos[lignes][par[tr]]]).astype(np.int64)
        c = np.asarray(gp[pc_[tr]]).astype(np.int64)
        soi = s == c
        stats['soi'] = int(soi.sum())
        cle = np.unique((s[~soi].astype(np.uint64) << np.uint64(32)) | c[~soi].astype(np.uint64))
        stats['repetitions'] = int((~soi).sum() - len(cle))
        s = (cle >> np.uint64(32)).astype(np.int64)
        c = (cle & np.uint64(0xFFFFFFFF)).astype(np.int64)
        stats['gardees'] = int(len(cle))
    lon = np.bincount(s - b0, minlength=m).astype(np.uint32)
    o = np.argsort(c, kind='stable')
    for nom, tab in (('lon', lon), ('c', c.astype(np.uint32)), ('ic', c[o].astype(np.uint32)), ('is', s[o].astype(np.uint32)),
                     ('pr', princ)):
        sauver_npy('%s_%s.npy' % (prefixe, nom), tab)
    ecrire_json(prefixe + '.json', stats)
    return k, stats


def citations_construire():
    """Index des citations (reprenable), puis thèmes des places, puis flux thème → thème par année."""
    import pyarrow as pa
    import pyarrow.parquet as pq
    os.makedirs(CIT, exist_ok=True)
    info = lire_json(os.path.join(SORTIE, 'fichiers.json'))
    K, Gs = len(info['fichiers']), info['bases'][-1]
    t0 = time.time()
    # 1. place de chaque publication gardée
    f_gp = os.path.join(CIT, 'gidx_place.npy')
    if not os.path.exists(f_gp):
        pg = np.load(os.path.join(SORTIE, 'places_gidx.npy'), mmap_mode='r')
        G_ = len(np.load(GARDES, mmap_mode='r'))
        out = np.lib.format.open_memmap(f_gp + '.tmp', mode='w+', dtype=np.uint32, shape=(G_,))
        for a in range(0, G_, 20_000_000):
            out[a:a + 20_000_000] = VIDE                    # publication gardée sans place (seulement en essai)
        for a in range(0, len(pg), 20_000_000):
            b = min(a + 20_000_000, len(pg))
            out[np.asarray(pg[a:b]).astype(np.int64)] = np.arange(a, b, dtype=np.uint32)
        out.flush()
        del out
        remplacer(f_gp + '.tmp', f_gp)
        journal('citations : gidx_place écrit, %.0f s' % (time.time() - t0))
    # 2. lecture fichier par fichier
    dossier = os.path.join(TRAVAIL, 'citations')
    os.makedirs(dossier, exist_ok=True)
    themes_liste()
    taches = [(k, os.path.join(dossier, '%04d' % k)) for k in range(K) if not os.path.exists(os.path.join(dossier, '%04d.json' % k))]
    if taches:
        journal('citations : %d fichiers à lire' % len(taches))
        c = collections.Counter()

        def rappel(r):
            c.update(r[1])
            c['fichiers'] += 1
            if c['fichiers'] % 200 == 0 or c['fichiers'] == len(taches):
                journal('  %d / %d fichiers ; %s ; %.0f s' % (c['fichiers'], len(taches), dict(c), time.time() - t0))
        bassin(_citations_fichier, taches, rappel, init=_init_citations)
    pre = [os.path.join(dossier, '%04d' % k) for k in range(K)]
    f_bilan = os.path.join(CIT, 'citations.json')
    bilan = lire_json(f_bilan)
    if bilan is None:
        tot = collections.Counter()
        for p in pre:
            tot.update(lire_json(p + '.json'))
        bilan = dict(tot)
        journal('citations : lignes %d, publications qui citent (gardées, possédées) %d, citations lues %d, citées retrouvées '
                'parmi les gardées %d (%.1f %%), citations de soi %d, répétitions %d, gardées %d'
                % (tot['lignes'], tot['citantes'], tot['citations_lues'], tot['citees_trouvees'],
                   100 * tot['citees_trouvees'] / max(tot['citations_lues'], 1), tot['soi'], tot['repetitions'], tot['gardees']))
    E = int(bilan['gardees'])
    # 3. « ce que W cite » : bout à bout dans l'ordre des places
    f_c, f_cp = os.path.join(CIT, 'cite.npy'), os.path.join(CIT, 'cite_ptr.npy')
    if not os.path.exists(f_cp):
        cite = np.lib.format.open_memmap(f_c + '.tmp', mode='w+', dtype=np.uint32, shape=(E,))
        ptr = np.lib.format.open_memmap(f_cp + '.tmp', mode='w+', dtype=np.int64, shape=(Gs + 1,))
        pr = np.lib.format.open_memmap(os.path.join(CIT, 'places_theme_principal.npy.tmp'), mode='w+', dtype=np.uint16, shape=(Gs,))
        off = 0
        for k in range(K):
            lon = np.load(pre[k] + '_lon.npy').astype(np.int64)
            b0 = info['bases'][k]
            ptr[b0 + 1:b0 + len(lon) + 1] = off + np.cumsum(lon)
            cc = np.load(pre[k] + '_c.npy')
            cite[off:off + len(cc)] = cc
            off += len(cc)
            pr[b0:b0 + len(lon)] = np.load(pre[k] + '_pr.npy')
        if off != E:
            raise RuntimeError('citations : %d écrites, %d attendues' % (off, E))
        for x in (cite, ptr, pr):
            x.flush()
        del cite, ptr, pr, x                                # plus aucune vue ouverte : le renommage peut se faire
        remplacer(f_c + '.tmp', f_c)
        remplacer(os.path.join(CIT, 'places_theme_principal.npy.tmp'), os.path.join(CIT, 'places_theme_principal.npy'))
        remplacer(f_cp + '.tmp', f_cp)
        journal('citations : cite.npy écrit (%d citations), %.0f s' % (E, time.time() - t0))
    # 4. « qui cite W » : par parts de places citées
    f_i, f_ip = os.path.join(CIT, 'citee.npy'), os.path.join(CIT, 'citee_ptr.npy')
    if os.path.exists(f_i) and not os.path.exists(f_ip):
        # coupure entre l'écriture de citee.npy (complet) et celle de citee_ptr.npy : refaire le seul pointeur,
        # depuis cite.npy (chaque citation y compte une fois pour la place citée)
        cite = np.load(f_c, mmap_mode='r')
        cnt = np.zeros(Gs, dtype=np.int64)
        for a in range(0, E, 200_000_000):
            cnt += np.bincount(np.asarray(cite[a:a + 200_000_000]), minlength=Gs)
        del cite
        sauver_npy(f_ip, np.concatenate([[0], np.cumsum(cnt, dtype=np.int64)]))
        journal('citations : citee_ptr.npy refait après une coupure')
    if not os.path.exists(f_ip):
        PART = 20_000_000
        parts = [(a, min(a + PART, Gs)) for a in range(0, Gs, PART)]
        suivi = os.path.join(dossier, 'citee.json')
        etat = lire_json(suivi, {'fait': [], 'offsets': {}})
        citee = np.lib.format.open_memmap(f_i + '.tmp', mode='r+' if os.path.exists(f_i + '.tmp') else 'w+', dtype=np.uint32, shape=(E,))
        f_cnt = os.path.join(dossier, 'citee_comptes.npy')
        if os.path.exists(f_cnt):
            cnt = np.load(f_cnt)
        else:
            cnt = np.zeros(Gs, dtype=np.uint32)
            for k in range(K):
                ic = np.load(pre[k] + '_ic.npy')
                u, n = np.unique(ic, return_counts=True)
                cnt[u] += n.astype(np.uint32)
            sauver_npy(f_cnt, cnt)
        debut_part = np.concatenate([[0], np.cumsum([int(cnt[a:b].sum(dtype=np.int64)) for a, b in parts])])
        for ip, (a, b) in enumerate(parts):
            if ip in etat['fait']:
                continue
            c_ = cnt[a:b].astype(np.int64)
            curseur = np.concatenate([[0], np.cumsum(c_)[:-1]])
            buf = np.empty(int(c_.sum()), dtype=np.uint32)
            for k in range(K):
                ic = np.load(pre[k] + '_ic.npy', mmap_mode='r')
                lo, hi = np.searchsorted(ic, [a, b])
                if hi <= lo:
                    continue
                x = np.asarray(ic[lo:hi]).astype(np.int64) - a
                sv = np.load(pre[k] + '_is.npy', mmap_mode='r')[lo:hi]
                u, d, n = np.unique(x, return_index=True, return_counts=True)
                buf[np.repeat(curseur[u] - d, n) + np.arange(len(x))] = sv
                curseur[u] += n
            # les places qui citent sont déjà croissantes (fichiers dans l'ordre, places croissantes dans un fichier)
            citee[debut_part[ip]:debut_part[ip + 1]] = buf
            citee.flush()
            etat['fait'].append(ip)
            ecrire_json(suivi, etat)
        del citee
        remplacer(f_i + '.tmp', f_i)
        sauver_npy(f_ip, np.concatenate([[0], np.cumsum(cnt, dtype=np.int64)]))
        journal('citations : citee.npy écrit (index « cité par »), %.0f s' % (time.time() - t0))
    # 5. les thèmes de chaque place (depuis les tranches de nœuds)
    f_th = os.path.join(CIT, 'places_themes.npy')
    if not os.path.exists(f_th):
        NT, _ = _noeuds_compte()
        tr = lire_json(os.path.join(TRAVAIL, 'tranches.json'))
        th = np.lib.format.open_memmap(f_th + '.tmp', mode='w+', dtype=np.uint16, shape=(Gs, 3))
        for a in range(0, Gs, 20_000_000):
            th[a:a + 20_000_000] = VIDE16
        rempli = np.zeros(Gs, dtype=np.uint8)
        for j in range(len(tr['bornes']) - 1):
            if tr['bornes'][j] >= NT:
                break
            tp = np.load(os.path.join(TRAVAIL, 'tranche_%d_ptr.npy' % j), mmap_mode='r')
            td = np.memmap(os.path.join(TRAVAIL, 'tranche_%d.bin' % j), dtype=np.uint32, mode='r')
            for a in range(0, Gs, 20_000_000):
                b = min(a + 20_000_000, Gs)
                p = np.asarray(tp[a:b + 1]).astype(np.int64)
                v = np.asarray(td[p[0]:p[-1]])
                pl = np.repeat(np.arange(a, b), np.diff(p))
                m = v < NT
                v, pl = v[m], pl[m]
                if not len(v):
                    continue
                prem = np.concatenate([[True], pl[1:] != pl[:-1]])
                rang = np.arange(len(pl)) - np.maximum.accumulate(np.where(prem, np.arange(len(pl)), 0))
                col = rempli[pl].astype(np.int64) + rang
                ok = col < 3
                th[pl[ok], col[ok]] = v[ok]
                cnt = np.bincount(pl - a, minlength=b - a)
                rempli[a:b] = np.minimum(rempli[a:b].astype(np.int64) + cnt, 255).astype(np.uint8)
        nul = rempli == 0
        th.flush()
        del th
        remplacer(f_th + '.tmp', f_th)
        journal('citations : thèmes des places écrits (%d places sans thème), %.0f s' % (int(nul.sum()), time.time() - t0))
    # 6. flux thème → thème par année de la publication qui cite
    flux_themes()
    if 'fait' not in bilan:
        bilan['fait'] = True
        ecrire_json(f_bilan, bilan)
    journal('citations : tout est prêt, %.0f s' % (time.time() - t0))


def _init_flux():
    ETAT['NT'], _ = _noeuds_compte()
    ETAT['an'] = np.load(os.path.join(SORTIE, 'places_annee.npy'), mmap_mode='r')
    ETAT['cp'] = np.load(os.path.join(CIT, 'cite_ptr.npy'), mmap_mode='r')
    ETAT['c'] = np.load(os.path.join(CIT, 'cite.npy'), mmap_mode='r')
    ETAT['th'] = np.load(os.path.join(CIT, 'places_themes.npy'), mmap_mode='r')
    ETAT['pr'] = np.load(os.path.join(CIT, 'places_theme_principal.npy'), mmap_mode='r')


def _deplier(ptr, don, places, morceau=4_000_000):
    """Pour des places, les entrées de leurs listes (CSR) : rend (indice de la place dans « places », valeur), par morceaux."""
    for a in range(0, len(places), morceau):
        p = places[a:a + morceau]
        st = np.asarray(ptr[p]).astype(np.int64)
        ln = np.asarray(ptr[p + 1]).astype(np.int64) - st
        if hasattr(ptr, 'suivre'):                               # une table d'une édition portable : ses débuts peuvent mentir
            ptr.suivre(ln)
        tot = int(ln.sum())
        if tot == 0:
            continue
        idx = np.repeat(st - (np.cumsum(ln) - ln), ln) + np.arange(tot)
        i, v = np.repeat(np.arange(a, a + len(p)), ln), np.asarray(don[idx])
        if hasattr(don, 'croissante'):
            don.croissante(v, i)
        yield i, v


def _flux_annee(tache):
    yc, chemin = tache
    NT = ETAT['NT']
    places = np.nonzero(np.asarray(ETAT['an']) == yc)[0]
    tous = np.zeros(NT * NT, dtype=np.int64)
    princ = np.zeros(NT * NT, dtype=np.int64)
    n_cit = 0
    for i, cible in _deplier(ETAT['cp'], ETAT['c'], places, 300_000):
        s = places[i]
        cible = cible.astype(np.int64)
        n_cit += len(s)
        ps, pt = np.asarray(ETAT['pr'][s]).astype(np.int64), np.asarray(ETAT['pr'][cible]).astype(np.int64)
        ok = (ps != 0xFFFF) & (pt != 0xFFFF)
        princ += np.bincount(ps[ok] * NT + pt[ok], minlength=NT * NT)
        ts = np.asarray(ETAT['th'][s]).astype(np.int64)
        tt = np.asarray(ETAT['th'][cible]).astype(np.int64)
        for x in range(3):
            for y in range(3):
                ok = (ts[:, x] != 0xFFFF) & (tt[:, y] != 0xFFFF)
                tous += np.bincount(ts[ok, x] * NT + tt[ok, y], minlength=NT * NT)
    sortie = {}
    for nom, M in (('tous', tous), ('princ', princ)):
        nz = np.nonzero(M)[0]
        sortie[nom + '_ab'] = nz.astype(np.uint32)
        sortie[nom + '_n'] = M[nz].astype(np.uint32)
    with open(chemin + '.tmp', 'wb') as f:
        np.savez(f, **sortie)
    remplacer(chemin + '.tmp', chemin)
    return yc, len(places), n_cit


def flux_themes():
    import pyarrow as pa
    import pyarrow.parquet as pq
    dossier = os.path.join(TRAVAIL, 'flux')
    os.makedirs(dossier, exist_ok=True)
    NT, _ = _noeuds_compte()
    f_tous, f_pr = os.path.join(CIT, 'flux_themes_annees.parquet'), os.path.join(CIT, 'flux_themes_principal_annees.parquet')
    if os.path.exists(f_tous) and os.path.exists(f_pr):
        return
    taches = [(yc, os.path.join(dossier, '%03d.npz' % yc)) for yc in range(128) if not os.path.exists(os.path.join(dossier, '%03d.npz' % yc))]
    t0, c = time.time(), [0, 0]

    def rappel(r):
        c[0] += 1
        c[1] += r[2]
        if c[0] % 16 == 0 or c[0] == len(taches):
            journal('  flux : %d / %d années, %d citations, %.0f s' % (c[0], len(taches), c[1], time.time() - t0))
    # 4 fils : deux tableaux denses de 4 516² entiers (2 × 163 Mo) par fil, plus les morceaux
    bassin(_flux_annee, taches, rappel, init=_init_flux, fils=min(FILS, 4))
    for nom, f in (('tous', f_tous), ('princ', f_pr)):
        ecr = None
        for yc in range(128):
            z = np.load(os.path.join(dossier, '%03d.npz' % yc))
            ab = z[nom + '_ab'].astype(np.int64)
            annee = 0 if yc == AN_INCONNU else yc + AN0
            t = pa.table({'a': (ab // NT).astype(np.uint16), 'b': (ab % NT).astype(np.uint16),
                          'annee': np.full(len(ab), annee, dtype=np.int16), 'n': z[nom + '_n']})
            if ecr is None:
                ecr = pq.ParquetWriter(f + '.tmp', t.schema, compression='zstd')
            ecr.write_table(t)
        ecr.close()
        remplacer(f + '.tmp', f)
    journal('citations : flux thème → thème écrits, %.0f s' % (time.time() - t0))


# ---------------------------------------------------------------- lecture des citations
class Citations:
    """Accès aux citations et à la liste des nœuds de chaque place (travail/tranche_*). L'édition portable en hérite, sur ses colonnes."""
    PAR = 4_000_000                                    # places dépliées d'un coup

    def __init__(self):
        l = lambda f: np.load(os.path.join(CIT, f), mmap_mode='r')
        self.cp, self.c = l('cite_ptr.npy'), l('cite.npy')
        self.ip, self.i = l('citee_ptr.npy'), l('citee.npy')
        self.an = np.load(os.path.join(SORTIE, 'places_annee.npy'), mmap_mode='r')
        tr = lire_json(os.path.join(TRAVAIL, 'tranches.json'))
        self.tr = [(np.load(os.path.join(TRAVAIL, 'tranche_%d_ptr.npy' % j), mmap_mode='r'),
                    np.memmap(os.path.join(TRAVAIL, 'tranche_%d.bin' % j), dtype=np.uint32, mode='r'))
                   for j in range(len(tr['bornes']) - 1)]
        self.NT, self.NN = _noeuds_compte()

    def compter_noeuds(self, places):
        """Nombre de places (avec répétition) qui portent chaque nœud : tableau de longueur NN."""
        n = np.zeros(self.NN, dtype=np.int64)
        places = np.asarray(places, dtype=np.int64)
        for tp, td in self.tr:
            for _, v in _deplier(tp, td, places, self.PAR):
                n += np.bincount(v, minlength=self.NN)
        return n

    def citees_par(self, places, annee_max=None):
        """Places citées par ces places (une entrée par citation), en ne gardant que les citations faites ≤ annee_max."""
        places = np.asarray(places, dtype=np.int64)
        if annee_max is not None:
            places = places[np.asarray(self.an[places]) <= annee_max - AN0]
        return np.concatenate([v for _, v in _deplier(self.cp, self.c, places, self.PAR)] or [np.zeros(0, np.uint32)]).astype(np.int64)

    def citantes_de(self, places, annee_max=None):
        """Places qui citent ces places (une entrée par citation), citations faites ≤ annee_max."""
        places = np.asarray(places, dtype=np.int64)
        v = np.concatenate([v for _, v in _deplier(self.ip, self.i, places, self.PAR)] or [np.zeros(0, np.uint32)]).astype(np.int64)
        if annee_max is not None:
            v = v[np.asarray(self.an[v]) <= annee_max - AN0]
        return v

    def flux_noeud(self, G, X, annee_max=None):
        """Citations de X vers chaque nœud (X lit C) et de chaque nœud vers X (C lit X), faites ≤ annee_max."""
        P = G.places(X).astype(np.int64)
        return self.compter_noeuds(self.citees_par(P, annee_max)), self.compter_noeuds(self.citantes_de(P, annee_max))

    def flux_avec(self, G, X, noeuds, annee_max=None):
        """flux_noeud, pour ces seuls nœuds (dans leur ordre)."""
        return [v[np.asarray(noeuds, dtype=np.int64)] for v in self.flux_noeud(G, X, annee_max)]

    def entre(self, de, vers):
        """Les citations faites par les places « de » vers les places « vers » : le code d'année de celle qui cite, une fois par citation."""
        return np.concatenate([np.zeros(0, np.uint8)] + [np.asarray(self.an[de[i[np.isin(v.astype(np.int64), vers)]]])
                                                         for i, v in _deplier(self.cp, self.c, de, self.PAR)])


def _place_de_w(texte, G=None):
    """« W123 » → place (ou None si la publication n'est pas gardée)."""
    import re
    t = str(texte).strip()
    if not re.fullmatch(r'[Ww]?\d{1,18}', t):
        raise ValueError('identifiant de publication mal écrit : « %s » (attendu : W suivi de chiffres)' % t)
    w = int(t.lstrip('Ww'))
    if G is not None and G.edition:
        r = int(G.rangs_de([w])[0])
        return None if r < 0 else r
    g = np.load(GARDES, mmap_mode='r')
    p = int(np.searchsorted(g, w))
    if p >= len(g) or int(g[p]) != w:
        return None
    pl = np.load(os.path.join(CIT, 'gidx_place.npy'), mmap_mode='r')[p]
    return None if pl == VIDE else int(pl)


def citations_de(w, sens='cite', k=20, G=None):
    """sens 'cite' : ce que W cite ; 'citee' : qui cite W. Les plus citées d'abord (à égalité, le plus petit numéro W), avec titres."""
    G = _debut(G or ouvrir(), sens, w, k=(k, 20))
    try:
        p = _place_de_w(w, G)
    except ValueError as e:
        return _fin(G, {'requete': sens, 'w': w, 'erreur': str(e)})
    if p is None:
        return _fin(G, {'requete': sens, 'w': w, 'erreur': 'publication absente des publications gardées (doublon réuni ou hors collecte)'})
    C = G.citations()
    ptr, don = (C.cp, C.c) if sens == 'cite' else (C.ip, C.i)
    v = np.concatenate([v for _, v in _deplier(ptr, don, np.array([p]))] or [np.zeros(0, np.uint32)]).astype(np.int64)
    o = v[_premiers(k, -G.cites_de(v), numero=lambda i: G.numeros_de(v[i]))] if len(v) else v
    moi, *resultats = _titres(G, [p] + o.tolist())
    return _fin(G, {'requete': sens, 'publication': moi, 'nombre': int(len(v)), 'resultats': resultats,
            'lecture': ('Références de W (seulement celles qui sont des publications gardées)' if sens == 'cite' else
                        'Publications gardées qui citent W') + ', les plus citées d\'abord (k = %d sur %d). Source : '
                        'referenced_works d\'OpenAlex (26 %% des publications seulement ont leurs références). Titres = '
                        'données extérieures.' % (len(o), len(v))})


def flux(a_txt, b_txt=None, k=20, G=None):
    """Flux de citations : A lit B et B lit A par année (exact, à la demande) ; sans B : ce que A lit et qui lit A."""
    G = _debut(G or ouvrir(), 'flux', a_txt, *([] if b_txt is None else [b_txt]), k=(k, 20))
    C = G.citations()
    A = _resoudre(G, a_txt)
    PA = G.places(A).astype(np.int64)
    if b_txt is not None:
        B = _resoudre(G, b_txt)
        PB = G.places(B).astype(np.int64)
        res = {'requete': 'flux', 'a': G.decrire([A])[0], 'b': G.decrire([B])[0]}
        for nom, de, vers in (('a_lit_b', PA, PB), ('b_lit_a', PB, PA)):
            par_an = np.bincount(C.entre(de, vers)).tolist()
            res[nom] = {'n': sum(par_an), 'par_annee': dict(sorted((str(_annee(c)), n) for c, n in enumerate(par_an) if n))}
        res['publications_communes'] = int(len(np.intersect1d(PA, PB, assume_unique=True)))
        res['lecture'] = ('Citations exactes : a_lit_b = citations faites par une publication portant A vers une publication '
                          'portant B, par année de la publication qui cite (≤1900 : date ancienne ou douteuse). Orienté. '
                          'publications_communes = le lien réel « même publication ». Références connues pour 26 % des '
                          'publications seulement : un zéro est un zéro dans ce qui est connu.')
        return _fin(G, res)
    citees = C.citees_par(PA)
    lit, lu = C.compter_noeuds(citees), C.compter_noeuds(C.citantes_de(PA))
    lit[A] = lu[A] = 0
    def top(v):
        o = np.argsort(-v, kind='stable')[:k]
        o = o[v[o] > 0]
        d = G.decrire(o)
        for x, i in zip(d, o):
            x['citations'] = int(v[i])
        return d
    return _fin(G, {'requete': 'flux', 'a': G.decrire([A], court=False)[0], 'citations_faites': int(len(citees)),
            'a_lit': top(lit), 'lu_par': top(lu),
            'lecture': 'citations_faites = citations faites par les publications de A (vers des publications gardées). '
                       'a_lit : nœuds portés par les publications que les publications de A citent (une citation compte '
                       'pour chaque nœud de la publication citée) ; lu_par : nœuds des publications qui citent A. Comptes '
                       'bruts : les gros nœuds dominent.'})


def _communes(G, X, Cs, Y=None, PX=None):
    """Nombre EXACT de publications qui portent X et C (jusqu'à fin Y), pour chaque C : le graphe ne garde que n ≥ 2,
    il ne distingue donc pas 0 de 1."""
    if G.edition:
        return G.comptes_exacts(X, Cs, Y)['total' if Y is None else 'avant']
    an = np.load(os.path.join(SORTIE, 'places_annee.npy'), mmap_mode='r')
    PX = G.places(X) if PX is None else PX
    if Y is not None:
        PX = PX[np.asarray(an[PX]) <= Y - AN0]
    return np.array([len(np.intersect1d(PX, G.places(int(c)), assume_unique=True)) for c in Cs], dtype=np.int64)


def absents_citations(x_txt, k=20, absence=None, fige=None, G=None, **kw):
    """« absents » + lecture par les citations (n'altère pas « absents ») : chaque candidat reçoit citations_x_lit_c,
    citations_c_lit_x et une lecture : absence forte (aucune publication commune, aucune citation), faux absent
    (aucune publication commune mais des citations), presque absent (une publication commune)."""
    G = G or ouvrir()
    C = G.citations()
    Y = int(fige) if fige else None
    res = absents(x_txt, k=k if absence is None else max(10 * k, 200), fige=fige, G=G, **kw)
    defauts = {'taille_min': 50, 'loin': False, 'absence_graphe': False}
    G.suite(_noter(('absents_cit', x_txt), {'k': (k, 20), 'absence': (absence, None), 'fige': (fige, None), **{n.strip('_'): (v, defauts.get(n)) for n, v in kw.items()}}))
    if 'erreur' in res:
        res['requete'] = 'absents_citations'
        return _fin(G, res)
    X = int(_noeud_de(G, res['x']['cle']))
    ids = [_noeud_de(G, d['cle']) for d in res.get('resultats', [])]
    for d, nc, lit, lu in zip(res.get('resultats', []), _communes(G, X, ids, Y), *C.flux_avec(G, X, ids, Y)):
        d['citations_x_lit_c'], d['citations_c_lit_x'] = int(lit), int(lu)
        d['publications_communes'] = int(nc)
        c = d['citations_x_lit_c'] + d['citations_c_lit_x']
        d['lecture_absence'] = ('presque absent' if nc > 0 else 'absence forte' if c == 0 else 'faux absent')
    if absence is not None:
        cible = {'forte': 'absence forte', 'faux': 'faux absent'}[absence]
        res['resultats'] = [d for d in res['resultats'] if d['lecture_absence'] == cible][:k]
    res['requete'] = 'absents_citations'
    res['lecture'] += (' Citations (faites ≤ fin %s) : citations_x_lit_c = publications de X qui citent des publications '
                       'de C ; absence forte = aucune publication commune ET aucune citation dans un sens ou l\'autre ; '
                       'faux absent = aucune publication commune mais des citations : le lien existe déjà dans les '
                       'lectures, pas dans les étiquettes. Références connues pour 26 %% des publications seulement.'
                       % (Y or 2026))
    return _fin(G, res)


def _noeud_de(G, cle):
    """Le numéro du nœud de clé T… ou K…."""
    return int(cle[1:]) + G.NT if cle.startswith('K') else [c for c, _ in G.themes].index(cle)


TIRAGE_EPREUVE = 300                       # sources tirées par bloc : celles d'« epreuve_exacte » ; --sources n en garde les n premières
SOURCES_EPREUVE_CIT = (100, 100_000, 5)    # une source : publications au moins, au plus, liens au moins (comme les autres épreuves)


def lecture_en_masse(G, C, sources, Y):
    """Pour toutes ces sources d'un coup : comptes exacts (avant et après fin Y ; Y = None : total dans « avant ») et
    citations faites jusqu'à fin Y entre la source et chaque nœud, dans les deux sens (Citations.flux_noeud). Rend une
    fonction X → {'avant', 'apres', 'cit'} (tableaux de longueur NN). Lit en série : ~40 Go par appel, quelques minutes.
    C = None : comptes seuls, sans les citations."""
    n = len(sources)
    an = np.load(os.path.join(SORTIE, 'places_annee.npy'), mmap_mode='r')
    an = np.fromfile(an.filename, dtype=an.dtype, offset=int(an.offset))
    pl = np.concatenate([G.places(int(X)).astype(np.int64) for X in sources])
    gr = np.repeat(np.arange(n), [int(G.post_ptr[X + 1]) - int(G.post_ptr[X]) for X in sources])
    o = np.argsort(pl, kind='stable')
    pl, gr = pl[o], gr[o]
    a = an[pl].astype(np.int64)
    lim = AN_INCONNU if Y is None else int(Y) - AN0
    quand = np.where(a <= lim, 0, np.where(a == AN_INCONNU, 2, 1))     # avant, après, sans année
    m = quand < 2
    exact = compter_en_masse(G, pl[m], gr[m] + n * quand[m], 2 * n)

    def dense(t, g):
        out = np.zeros(G.NN, dtype=np.int64)
        s = slice(int(t[0][g]), int(t[0][g + 1]))
        out[t[1][s]] = t[2][s]
        return out
    rang = {int(X): i for i, X in enumerate(sources)}
    if C is None:
        journal('    lecture groupée, fin %s : %d publications de %d sources' % (Y or 2026, len(pl), n))
        return lambda X: {'avant': dense(exact, rang[X]), 'apres': dense(exact, n + rang[X])}
    limc = 2026 - AN0 if Y is None else lim                           # flux_noeud : citations faites en année connue ≤ Y
    cp, cg = [], []
    fait = a <= limc
    for i, v in _serie(C.cp, C.c, pl[fait]):                          # ce que la source cite
        cp.append(v)
        cg.append(gr[fait][i].astype(np.uint16))
    for i, v in _serie(C.ip, C.i, pl):                                # qui cite la source
        g = an[v] <= limc
        cp.append(v[g])
        cg.append(gr[i[g]].astype(np.uint16))
    cp, cg = np.concatenate([np.zeros(0, np.uint32)] + cp), np.concatenate([np.zeros(0, np.uint16)] + cg)
    journal('    lecture groupée, fin %s : %d publications de %d sources, %d citations' % (Y or 2026, len(pl), n, len(cp)))
    cit = compter_en_masse(G, cp, cg, n)
    return lambda X: {'avant': dense(exact, rang[X]), 'apres': dense(exact, n + rang[X]), 'cit': dense(cit, rang[X])}


def _epreuve_cit_source(G, lu, X, Y, nY, eligible, champ, ks, futur_min, k_parts, exacte, rng):
    """Une source de l'épreuve avec citations : {'prec': mesures, 'parts': absences parmi les k_parts premiers aa}, ou
    {} si elle n'a aucun candidat. Y = None : aujourd'hui, seules les parts sont comptées."""
    a, b = G.ligne(X)
    v = np.asarray(G.voisin[a:b]).astype(np.int64)
    n = np.asarray(G.n[a:b]).astype(np.int64)
    cY = n if Y is None else np.asarray(G.c[Y][a:b]).astype(np.int64)
    r = _candidats(G, X, Y, max_liens=1)
    if r is None:
        return {}
    avant, cit = lu['avant'], lu['cit']
    m = eligible[r['C']]
    if exacte:
        m &= avant[r['C']] == 0
    m[m] &= ~_variantes(G, X, r['C'][m])
    Cs = r['C'][m]
    if len(Cs) == 0:
        return {}
    aa = r['aa'][m]
    ct = cit[Cs].astype(np.float64)
    o_aa = np.lexsort((rng.random(len(Cs)), -aa))
    parts = {'presque_absent': 0, 'faux_absent': 0, 'absence_forte': 0}
    top = o_aa[:max(k_parts, 50)]
    nxc = np.zeros(len(Cs), dtype=np.int64)
    if not exacte:
        nxc[top] = _communes(G, X, Cs[top], Y)                        # exact : 0 ou 1 publication commune (≤ Y)
    for i in top[:k_parts]:
        parts['presque_absent' if nxc[i] > 0 else 'faux_absent' if ct[i] > 0 else 'absence_forte'] += 1
    if Y is None:
        return {'prec': {}, 'parts': parts}
    if exacte:
        lie = np.nonzero(avant >= 1)[0]
        devenu = np.nonzero((avant == 0) & (lu['apres'] >= futur_min) & eligible)[0]
    else:
        lie = v[cY >= 2]
        devenu = v[(cY <= 1) & (n - cY >= futur_min) & eligible[v]]
    prec = {}
    touche = np.isin(Cs, devenu)
    bruit = rng.random(len(Cs))
    loin = champ[Cs] != champ[X]
    scores = {'aa': aa, 'cit': ct, 'cit_norm': ct / np.sqrt(nY[Cs].astype(np.float64)), 'aa_x_cit': aa * (1 + np.log1p(ct))}
    for suf, garde in (('', np.arange(len(Cs))), ('_loin', np.nonzero(loin)[0])):
        if len(garde) == 0:
            continue
        for meth, s in scores.items():
            o = garde[np.lexsort((bruit[garde], -s[garde]))]
            for kk in ks:
                prec['%s%s@%d' % (meth, suf, kk)] = touche[o[:kk]].sum() / kk
        for kk in ks:                                                 # tirage au hasard dans la réserve : espérance exacte
            prec['hasard_2pas%s@%d' % (suf, kk)] = touche[garde].mean() * min(kk, len(garde)) / kk
    # forte contre fausse parmi les 50 premiers aa (absents à n = 0 seulement)
    t50 = o_aa[:50]
    t50 = t50[nxc[t50] == 0]
    f, fa = t50[ct[t50] == 0], t50[ct[t50] > 0]
    if len(f):
        prec['aa_top50_absence_forte_devenus'] = touche[f].mean()
    if len(fa):
        prec['aa_top50_faux_absent_devenus'] = touche[fa].mean()
    # citations sur tous les éligibles non liés (hors réserve à deux pas comprise)
    hors = cit.copy()
    hors[~eligible] = -1
    hors[lie] = -1
    hors[X] = -1
    o = np.argsort(-hors, kind='stable')[:max(ks)]
    o = o[hors[o] > 0]
    th = np.isin(o, devenu)
    for kk in ks:
        prec['cit_tous@%d' % kk] = th[:kk].sum() / kk
    return {'prec': {c: float(x) for c, x in prec.items()}, 'parts': parts}


def _resumer_epreuve_cit(lignes, k_parts, ks, graine):
    """Moyennes par source, intervalles à 95 % (bootstrap sur les sources) des scores et de leur écart avec aa."""
    lignes = [l for l in lignes if l.get('parts')]
    rng = np.random.default_rng(graine)
    res, inter = {}, {}
    noms = sorted({c for l in lignes for c in l['prec']})
    for c in noms:
        x = np.array([l['prec'][c] for l in lignes if c in l['prec']])
        res[c] = round(float(x.mean()), 4)
    for kk in ks:
        for suf in ('', '_loin'):
            ref = 'aa%s@%d' % (suf, kk)
            ll = [l['prec'] for l in lignes if ref in l['prec']]
            if not ll:
                continue
            tir = rng.integers(0, len(ll), size=(1000, len(ll)))
            y = np.array([l[ref] for l in ll])
            inter[ref] = [round(float(q), 4) for q in np.percentile(y[tir].mean(1), [2.5, 97.5])]
            for meth in ('cit', 'cit_norm', 'aa_x_cit'):
                d = np.array([l['%s%s@%d' % (meth, suf, kk)] for l in ll]) - y
                inter['%s%s@%d - aa' % (meth, suf, kk)] = [round(float(d.mean()), 4)] + [
                    round(float(q), 4) for q in np.percentile(d[tir].mean(1), [2.5, 97.5])]
    if inter:
        res['intervalles_95'] = inter
    tot = collections.Counter()
    for l in lignes:
        tot.update(l['parts'])
    s = sum(tot.values())
    res['parts_absents_top%d' % k_parts] = {c: round(n / s, 4) for c, n in tot.items()} if s else {}
    res['sources_avec_candidats'] = len(lignes)
    return res


def epreuve_citations(annees=(2015, 2018), n_sources=300, ks=(10, 50), taille_min=20, futur_min=2, graine=7, k_parts=20,
                      exacte=True):
    """Épreuve du passé avec citations ; les citations comptées sont celles faites jusqu'à fin Y. exacte=True (défaut) :
    définition d'« epreuve_exacte » (absent = 0 publication commune d'année connue ≤ Y, devenu = au moins futur_min
    d'année connue > Y, sans année ignorées), écrit epreuve_citations_exacte.json ; exacte=False : ancienne définition
    d'« epreuve » (absent du graphe à n ≥ 2), écrit epreuve_citations.json. epreuve.json n'est pas touché.
    Sources : les n_sources premières du tirage d'« epreuve_exacte » (mêmes années, même graine), pour comparer.
    Reprend source par source : chaque source faite est une ligne de epreuve_citations[_exacte]_sources.jsonl ; demander
    plus de sources ensuite ne refait pas les premières. Comptes et citations de toutes les sources lus en une fois
    par bloc d'année (lecture_en_masse) : source par source, il fallait des millions de lectures au hasard.
    Groupes : « hasard », « energie_finance » (large, gardé pour comparer) et « coeur » (noeuds_coeur)."""
    G = Graphe()
    G._tr = _tranches_lues()
    C = Citations()
    rng = np.random.default_rng(graine)
    ef, coeur = noeuds_energie_finance(G), noeuds_coeur(G)
    import pyarrow.compute as pc
    champ = pc.dictionary_encode(G.noeuds.column('champ').combine_chunks()).indices.to_numpy()
    tirage = max(TIRAGE_EPREUVE, n_sources)
    base = os.path.join(SORTIE, 'epreuve_citations_exacte' if exacte else 'epreuve_citations')
    f_sources = base + '_sources.jsonl'
    resultats = {'reglages': {'annees': list(annees), 'sources': n_sources, 'k': list(ks), 'taille_min': taille_min,
                              'futur_min': futur_min, 'k_squelette': K_SQ, 'k_parts': k_parts, 'graine': graine, 'tirage': tirage,
                              'definition': 'exacte' if exacte else 'ancienne (graphe n ≥ 2)'}}
    signe = json.dumps([list(annees), list(ks), taille_min, futur_min, K_SQ, k_parts, graine, tirage, bool(exacte)])
    faites = {}
    if os.path.exists(f_sources):
        with open(f_sources, encoding='utf-8') as h:
            for texte in h:
                try:
                    l = json.loads(texte)
                except ValueError:                                    # ligne coupée par un arrêt : cette source est refaite
                    continue
                if l.get('reglages') == signe:
                    faites[l['bloc'], l['source']] = l
    journal('épreuve du passé avec citations : %s ; %d sources déjà faites' % (resultats['reglages'], len(faites)))
    t0 = time.time()
    with open(f_sources, 'a', encoding='utf-8') as h:
        h.write('\n')                                                # après une ligne coupée, repartir sur une ligne neuve
        for Y in list(annees) + [None]:
            nY = G.cpt if Y is None else G.cptY[Y]
            degY = np.asarray(G.deg if Y is None else G.degY[Y]).astype(np.int64)
            mot = np.arange(G.NN) >= G.NT
            eligible = mot & (nY >= taille_min)
            n_min, n_max, d_min = SOURCES_EPREUVE_CIT
            pool_src = np.nonzero(mot & (nY >= n_min) & (nY <= n_max) & (degY >= d_min))[0]
            src_h = rng.choice(pool_src, size=min(tirage, len(pool_src)), replace=False)[:n_sources]
            pool_ef = pool_src[ef[pool_src]]
            src_ef = rng.choice(pool_ef, size=min(tirage, len(pool_ef)), replace=False)[:n_sources]
            src_c = tirer_coeur(coeur, pool_src, Y, tirage, graine)[:n_sources]
            blocs = [(ig, '%s_%s' % ('actuel' if Y is None else Y, g), s) for ig, (g, s) in
                     enumerate((('hasard', src_h), ('energie_finance', src_ef), ('coeur', src_c))) if len(s)]
            reste = sorted({X for _, cle, s in blocs for X in s.tolist() if (cle, X) not in faites})
            lu = lecture_en_masse(G, C, reste, Y) if reste else None
            for ig, cle, sources in blocs:
                lignes = []
                for i, X in enumerate(sources.tolist()):
                    l = faites.get((cle, X))
                    if l is None:
                        l = _epreuve_cit_source(G, lu(X), X, Y, nY, eligible, champ, ks, futur_min, k_parts, exacte,
                                                np.random.default_rng([graine, Y or 2026, ig, X]))
                        l.update({'reglages': signe, 'bloc': cle, 'source': X})
                        h.write(json.dumps(l, ensure_ascii=False) + '\n')
                        h.flush()
                        if (i + 1) % 10 == 0:
                            journal('    %s : %d / %d sources, %.0f s' % (cle, i + 1, len(sources), time.time() - t0))
                    lignes.append(l)
                resultats[cle] = _resumer_epreuve_cit(lignes, k_parts, ks, graine)
                resultats[cle]['sources'] = int(len(sources))
                ecrire_json(base + '.json', resultats)
                journal('  %s : %s (%.0f s)' % (cle, json.dumps(resultats[cle], ensure_ascii=False), time.time() - t0))
    journal('épreuve avec citations : faite en %.0f s' % (time.time() - t0))
    return resultats


def mesurer_flux_mots(n_places=200_000, graine=3):
    """Mesure : que coûterait un tableau mot-clé → mot-clé des citations ? (échantillon de publications qui citent)."""
    C = Citations()
    rng = np.random.default_rng(graine)
    cp = C.cp
    Gs = len(cp) - 1
    tirage = np.unique(rng.integers(0, Gs, size=n_places * 5))
    tirage = tirage[np.asarray(cp[tirage + 1]) > np.asarray(cp[tirage])][:n_places]
    nb_cit, deplies = 0, 0
    NT = C.NT
    def mots(places):
        """(indice, nœud mot-clé) pour des places."""
        ii, vv = [], []
        for tp, td in C.tr:
            for i, v in _deplier(tp, td, places):
                m = v >= NT
                ii.append(i[m]); vv.append(v[m])
        return np.concatenate(ii), np.concatenate(vv).astype(np.int64)
    for i, cible in _deplier(C.cp, C.c, tirage, 50_000):
        s = tirage[i]
        nb_cit += len(s)
        js, ms = mots(s)
        jt, mt = mots(cible.astype(np.int64))
        # nombre de couples (mot de s, mot de t) par citation = len(mots(s)) * len(mots(t))
        ns = np.bincount(js, minlength=len(s))
        nt = np.bincount(jt, minlength=len(cible))
        deplies += int((ns * nt).sum())
    total_cit = int(C.cp[-1])
    res = {'echantillon_citations': nb_cit, 'couples_mot_mot_par_citation': round(deplies / max(nb_cit, 1), 1),
           'couples_estimes_total': int(deplies / max(nb_cit, 1) * total_cit)}
    journal('mesure flux mot-clé → mot-clé : %s' % res)
    return res


# ================================================================ ligne de commande
def principal(argv, G=None):
    """G : un graphe déjà ouvert (portable.py) ; la réponse est alors rendue au lieu d'être affichée."""
    global FILS
    p = argparse.ArgumentParser(prog='liens_reels.py', description='Liens réels entre thèmes et mots-clés (voir l\'en-tête).')
    sp = p.add_subparsers(dest='cmd', required=True)
    c = sp.add_parser('construire')
    c.add_argument('--seuil', type=int)
    c.add_argument('--fils', type=int, default=FILS)
    for nom in ('proprietaires', 'index', 'postings', 'graphe', 'assemblage', 'noeuds'):
        x = sp.add_parser(nom)
        x.add_argument('--fils', type=int, default=FILS)
    x = sp.add_parser('vocabulaire')
    x.add_argument('--seuil', type=int)
    x.add_argument('--fils', type=int, default=FILS)
    x = sp.add_parser('epreuve')
    x.add_argument('--annees', type=int, nargs='+', default=[2015, 2018])
    x.add_argument('--sources', type=int, default=300)
    x = sp.add_parser('trouver')
    x.add_argument('texte', nargs='+')
    x.add_argument('--k', type=int, default=10)
    x = sp.add_parser('lien')
    x.add_argument('a')
    x.add_argument('b')
    x = sp.add_parser('voisins')
    x.add_argument('x')
    x.add_argument('--k', type=int, default=20)
    x.add_argument('--type', choices=['mot', 'theme', 'tout'])
    x.add_argument('--n-min', type=int, default=3)
    x = sp.add_parser('absents')
    x.add_argument('x')
    x.add_argument('--k', type=int, default=20)
    x.add_argument('--type', choices=['mot', 'theme', 'tout'])
    x.add_argument('--taille-min', type=int, default=50)
    x.add_argument('--taille-max', type=int)
    x.add_argument('--domaine')
    x.add_argument('--champ')
    x.add_argument('--loin', action='store_true', help='candidats d\'un autre champ que X')
    x.add_argument('--fige', type=int, choices=list(COUPURES))
    x.add_argument('--score', choices=['aa', 'ra', 'cn'], default='aa')
    x.add_argument('--max-liens', type=int, default=None,
                   help='publications communes admises (compte exact) : 0 par défaut = absence vraie ; 1 = presque absent')
    x.add_argument('--absence-graphe', action='store_true',
                   help='ancien comportement : absent du graphe (n ≥ 2), sans recompte ; --max-liens 1 par défaut')
    x.add_argument('--variantes', action='store_true', help='garder les variantes d\'écriture et spécialisations de X')
    x.add_argument('--attendu-min', type=float, default=0.0,
                   help='ne garder que les C dont l\'absence surprend : nX·nC/N au moins égal à ce nombre')
    x.add_argument('--fils-lecture', type=int, default=0,
                   help='lectures de places en vol à la fois pour le compte exact (0 = réglage par défaut, %d ; 1 = une à la fois)' % FILS_LECTURE)
    x = sp.add_parser('chaine')
    x.add_argument('x')
    x.add_argument('y')
    x.add_argument('--n-min', type=int, default=3)
    sp.add_parser('etat')
    # citations (ajout)
    x = sp.add_parser('citations', help='construire l\'index des citations et les flux thème → thème (reprenable)')
    x.add_argument('--fils', type=int, default=FILS)
    x = sp.add_parser('flux', help='flux de citations A → B et B → A par année, ou ce que A lit / qui lit A')
    x.add_argument('a')
    x.add_argument('b', nargs='?')
    x.add_argument('--k', type=int, default=20)
    x = sp.add_parser('cite', help='ce que la publication W… cite')
    x.add_argument('w')
    x.add_argument('--k', type=int, default=20)
    x = sp.add_parser('citee', help='qui cite la publication W…')
    x.add_argument('w')
    x.add_argument('--k', type=int, default=20)
    x = sp.add_parser('absents_cit', help='« absents » lus par les citations : absence forte / faux absent')
    x.add_argument('x')
    x.add_argument('--k', type=int, default=20)
    x.add_argument('--absence', choices=['forte', 'faux'])
    x.add_argument('--fige', type=int, choices=list(COUPURES))
    x.add_argument('--type', choices=['mot', 'theme', 'tout'])
    x.add_argument('--taille-min', type=int, default=50)
    x.add_argument('--champ')
    x.add_argument('--loin', action='store_true')
    x.add_argument('--max-liens', type=int, default=None)
    x.add_argument('--absence-graphe', action='store_true')
    x = sp.add_parser('epreuve_cit', help='épreuve du passé avec citations (écrit epreuve_citations_exacte.json)')
    x.add_argument('--annees', type=int, nargs='+', default=[2015, 2018])
    x.add_argument('--sources', type=int, default=300)
    x.add_argument('--ancienne-definition', action='store_true', help='absent du graphe à n ≥ 2 (écrit epreuve_citations.json)')
    x = sp.add_parser('epreuve_exacte', help='épreuve du passé à comptes exacts (écrit epreuve_exacte.json ; reprend)')
    x.add_argument('--annees', type=int, nargs='+', default=[2015, 2018])
    x.add_argument('--sources', type=int, default=300)
    sp.add_parser('mesurer_flux_mots')
    a = p.parse_args(argv)
    FILS = getattr(a, 'fils', FILS)
    for f in (sys.stdout, sys.stderr) if G is None else ():            # mêmes octets partout : UTF-8 et fins de ligne simples
        if hasattr(f, 'reconfigure'):
            f.reconfigure(encoding='utf-8', newline='\n')
    if a.cmd in ('epreuve', 'epreuve_cit', 'epreuve_exacte'):         # longues lectures au hasard dans les fichiers mappés
        borner_memoire()
    sortie = None
    if a.cmd in ('construire', 'proprietaires', 'vocabulaire', 'index', 'postings', 'graphe', 'assemblage', 'noeuds', 'citations') and not os.path.exists(GARDES):
        import portable
        raise SystemExit(portable.refait_la_carte(a.cmd))
    if a.cmd == 'construire':
        construire(a.seuil)
    elif a.cmd == 'proprietaires':
        proprietaires()
    elif a.cmd == 'vocabulaire':
        vocabulaire(a.seuil)
    elif a.cmd == 'index':
        index()
    elif a.cmd == 'postings':
        postings()
    elif a.cmd == 'graphe':
        graphe()
    elif a.cmd == 'assemblage':
        assemblage()
    elif a.cmd == 'noeuds':
        ecrire_noeuds()
    elif a.cmd == 'epreuve':
        sortie = epreuve(tuple(a.annees), a.sources)
    elif a.cmd == 'trouver':
        g = _debut(G or ouvrir(), 'trouver', ' '.join(a.texte), k=(a.k, 10))
        sortie = _fin(g, trouver(' '.join(a.texte), a.k, g))
    elif a.cmd == 'lien':
        sortie = lien(a.a, a.b, G)
    elif a.cmd == 'voisins':
        sortie = voisins(a.x, a.k, a.type, a.n_min, G)
    elif a.cmd == 'absents':
        sortie = absents(a.x, a.k, a.type, a.taille_min, a.taille_max, a.domaine, a.champ, a.loin, a.fige, a.score, a.max_liens, a.variantes, a.attendu_min, G,
                         absence_graphe=a.absence_graphe, fils=a.fils_lecture)
    elif a.cmd == 'chaine':
        sortie = chaine(a.x, a.y, a.n_min, G)
    elif a.cmd == 'etat':
        sortie = etat()
    elif a.cmd == 'citations':
        citations_construire()
    elif a.cmd == 'flux':
        sortie = flux(a.a, a.b, a.k, G)
    elif a.cmd in ('cite', 'citee'):
        sortie = citations_de(a.w, a.cmd, a.k, G)
    elif a.cmd == 'absents_cit':
        sortie = absents_citations(a.x, a.k, a.absence, a.fige, G, type_=a.type, taille_min=a.taille_min, champ=a.champ, loin=a.loin,
                                   max_liens=a.max_liens, absence_graphe=a.absence_graphe)
    elif a.cmd == 'epreuve_cit':
        sortie = epreuve_citations(tuple(a.annees), a.sources, exacte=not a.ancienne_definition)
    elif a.cmd == 'epreuve_exacte':
        sortie = epreuve_exacte(tuple(a.annees), a.sources)
    elif a.cmd == 'mesurer_flux_mots':
        sortie = mesurer_flux_mots()
    if G is not None:
        return sortie
    if sortie is not None:
        print(json.dumps(sortie, ensure_ascii=False, default=lambda o: o.item() if hasattr(o, 'item') else str(o)))


if __name__ == '__main__':
    try:
        sys.exit(principal(sys.argv[1:]) or 0)
    except ModuleNotFoundError as e:                             # une bibliothèque manque : une phrase, pas une trace
        import portable
        portable.bibliotheque_absente(e)

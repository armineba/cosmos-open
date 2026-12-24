# -*- coding: utf-8 -*-
"""Le moteur : interroger le cosmos par le sens, pour des agents IA. Réponses en JSON, calcul sur la carte graphique.

POURQUOI
  La position 3D d'un point ne garde que son domaine (direction juste à ~12° près) : deux points voisins sur la carte
  ne parlent pas forcément de la même chose. Le sens fin est le vecteur de 1024 nombres rendu par l'élève (eleve.py),
  jeté après le placement. Le moteur en garde un CODE COURT par point (D octets) et cherche dedans.
  Requête reine : « voici une idée ; quelles publications en sont les plus proches, dans chaque constellation ? »
  (chercher --par cat) : les idées venues des domaines éloignés, à importer dans les domaines du centre.

MÉTHODE
  1. Réduction (« base ») : ACP sur les vecteurs de l'élève d'un échantillon des exemples (eleve_exemples.parquet),
     sans recentrage (le sens moyen est déjà retiré) : les D premiers axes gardent l'essentiel des produits scalaires.
     Puis un octet signé par axe, avec un pas propre à chaque axe ; en option les lignes sont ramenées à la norme 1
     avant l'octet. La fidélité (part des 10 et des 100 plus proches voisins retrouvés par rapport au vecteur complet,
     requêtes tenues à l'écart de la base) est mesurée pour D = 16 … 64, avec et sans normalisation, et écrite dans
     base.log. D = 32 sauf gain net à 48 (au moins 5 points de plus sur la part des 10).
  2. Codes (« codes ») : chaque publication est relue exactement comme par carte.py oeuvres (mêmes préparateurs,
     même élève), ligne pour ligne dans l'ordre de places/oa_NNNN.parquet (les id sont comparés, tout écart arrête
     le passage), et son code et ses attributs sont écrits dans des tableaux plats. Les sujets et les moissons ont
     des vecteurs du grand modèle (vecteurs.npy, moissons_vecteurs.npy) : même recentrage, même réduction.
  3. Requêtes : un texte est lu par le grand modèle (l'élève l'imite : même espace), recentré, réduit, puis comparé
     à tous les codes : produit matriciel en demi-précision par blocs, meilleurs k de chaque bloc (par constellation
     avec --par cat) fusionnés avec les meilleurs déjà vus ; un bloc ne fournit que les points qui battent le k-ième
     actuel de leur groupe. Les filtres sont des masques calculés sur la carte graphique. Le score est le produit
     scalaire des vecteurs réduits (≈ ressemblance de sens, 1 = identique).
     Requête adaptée (chercher, mesurer, ponts, chemin ; couche oa ; commande « adaptateur ») : un code oa est l'image par l'élève de « titre | mots-clés »
     ET des 3 thèmes de la publication ; une requête, l'image par le grand modèle du seul texte. Les deux ne se
     ressemblent donc pas assez (cos ~0,76 pour un titre et sa propre publication). L'adaptateur, une application
     linéaire apprise sur 180 000 titres (moindres carrés : [grand modèle, élève aux 3 thèmes prédits par la carte, 1] vers
     le code), rend le code que la publication aurait : cos ~0,88 sur 20 000 titres tenus à l'écart. Il ne vaut que pour la
     réduction, l'élève et la carte de son apprentissage (sinon, ou s'il manque : requête telle quelle, et la réponse dit
     pourquoi). Sujets et moissons, codés par le grand modèle, gardent la requête telle quelle : une requête a donc deux
     versions, une par sorte de couche (pour_couche). Une seule fonction lit les textes de chercher, mesurer, ponts,
     chemin et du langage (langage.py) : Moteur.lire_requetes. Un centre choisi (--centre) reste lu tel quel.
  4. Mémoire : au démarrage, mesure du libre (carte graphique : le plus petit de torch.cuda.mem_get_info et de
     nvidia-smi, le premier étant optimiste sous Windows ; RAM). Budget sur la carte graphique : la moitié du libre
     (--budget-go pour le fixer), le reste pour l'affichage. Dans ce budget, dans l'ordre : le grand modèle (si au
     moins 4 Go sont libres, sinon il tourne sur le processeur), la place de travail (taille des blocs), puis pour le
     service seulement les colonnes des filtres (d, cat, an, cites) et autant de lignes de codes que possible.
     Le reste passe par blocs à chaque requête, le transfert du bloc suivant pendant le calcul du bloc courant,
     depuis la RAM épinglée (service, si la RAM libre le permet avec 6 Go de marge) ou depuis les fichiers mappés.
     Sans carte graphique (ou --processeur) : tout sur le processeur. La ligne de commande seule n'installe rien à
     demeure (une seule requête). Les choix sont rendus par « etat ».

FICHIERS (brut/_cosmos/moteur/)
  reduction.npz   V (1024, D) axes de l'ACP ; echelle (D) pas de l'octet ; normaliser (0/1) ; tableau (fidélité, JSON)
  base.log        tableau de fidélité et choix de D
  themes.json     noms des thèmes OpenAlex dans l'ordre de la carte (rang 0 = aucun)
  oa/, sujets/, moissons/   une couche par dossier ; un tableau .npy par colonne ; ligne i = le même point partout,
                  et pour oa = la ligne i de la suite des places/oa_NNNN.parquet listés dans index.json :
     code.npy    int8 (n, D)   le code de sens
     dir.npy     int16 (n, 3)  direction x 32767 (comme places/)
     d.npy       uint16        distance au centre x 65535
     cellule.npy uint32        cellule d'affichage (outils.cellules)
     cat.npy     uint8         constellation (rang dans reglages.json)
     an.npy      uint8         année - 1870 (0 = inconnue ou hors 1871-2125)
     cites.npy   uint8         floor(12 x log2(1 + citations))
     theme.npy   uint16        rang du thème principal dans themes.json (0 = aucun ; sujets, moissons : le plus ressemblant)
     id.npy      uint64        numéro OpenAlex (W…) ; numéro de ligne (« rang ») pour sujets et moissons
     ex.npy      uint16        exemplaires regroupés par le dédoublonnage (plafonné à 65535)
     index.json  fichiers d'origine (numéro k, nom, lignes, première ligne ici, taille, date), numéros faits, signature.
                 Les fichiers sont faits dans l'ordre : les lignes valides sont celles des fichiers faits en tête.
  oa/gardes_rang.npy  uint32 aligné sur gardes_ids.npy : ligne + 1 de chaque publication ici (0 = absente)
  sujets/titres.json  nom et identifiant (c012-03…) de chaque sujet

IDENTIFIANTS DANS LES RÉPONSES : « W123 » publication OpenAlex, « S12 » sujet de rang 12, « M345 » moisson de rang 345.

COMMANDES (depuis le dossier du projet, avec PYTHONIOENCODING=utf-8 : python cosmos/moteur.py …)
  base [--dim D] [--processeur]            ajuste la réduction, mesure la fidélité (≈ 2 min)
  codes [--fichiers N] [--preparateurs P] [--couche oa,sujets,moissons] [--processeur]
                                           passage complet, reprenable ; arrêter le service avant.
                                           moissons.parquet refait ensuite : la couche moissons est écartée, et c'est dit,
                                           jusqu'à « carte.py moissons » puis « codes --couche moissons »
  servir [port] [--budget-go X]            service local 127.0.0.1:8788, garde modèle et données chauds
  situer "texte"…                          où tombe un texte : d, direction, cellule, constellation, thèmes, sujets proches
  chercher "texte"… [--k 20] [--par cat] [--cat vivant,terre] [--d-min x] [--d-max x] [--annee-min a]
                    [--annee-max a] [--cites-min c] [--couche oa,sujets,moissons] [--requete adaptee|grand]
                    (--requete vaut aussi pour mesurer, ponts, chemin)
                                           plusieurs couches (chercher, voisins, mesurer) : la première lue (oa, sinon
                                           sujets, sinon moissons) fait la réponse ; chaque autre a sa propre liste, 5 au
                                           plus (AUTRES_K), dans « autres_couches ». Leurs scores ne se comparent pas (voir
                                           dire_a_part). Pour en lire plus : --couche moissons
  adaptateur [--n 200000] [--processeur]   apprend la requête adaptée (~6 min) ; à refaire après base, codes ou un
                                           nouvel élève ; journal adaptateur.log
  chercher --mots ; mesurer (toujours, si l'index des mots est là ; --sans-mots pour le sens seul)
                                           deux voies à tour de rôle : le sens, puis les mots du titre (BM25 ; index de
                                           liens.etape_mots) ; chaque publication dit la voie qui l'a ramenée (voie : sens,
                                           mots, ou les deux) et la part des mots du texte que porte son titre (part_mots) ;
                                           score reste la ressemblance de sens : la liste n'est donc pas triée par score.
                                           mesurer lit alors 50 titres par le sens et 50 par les mots pour « couverture » ;
                                           presence, actualite et voisinage restent ceux du sens
  chercher "idée" --relire N               pour savoir si une idée est déjà publiée : N titres (moitié par le sens, moitié par
                                           les mots) sont relus avec le modèle entier, les k plus proches rendus (score_relu).
                                           Gain et coût mesurés : RELIRE_MESURE
  titre "titre exact"… [--k 10]            la ou les publications oa qui portent ce titre, à coup sûr (table des titres,
                                           liens.etape_titres : « liens --etapes titres ») ; casse, accents, ponctuation,
                                           espaces et balises ne comptent pas ; une faute de frappe ou un mot de trop :
                                           rien (prendre chercher). Sans modèle de langue : quelques ms par le service
  voisins W123 [mêmes options que chercher]
  region (--cellule N | "texte" | --direction x,y,z) [--angle 10] [--d-min x] [--d-max x] [filtres]
  point W123                               tout sur un point
  etat                                     ce qui est chargé, effectifs, mémoire, dates des fichiers lus
  mesurer "idée"|W123|S12… [--k 10] [--n 2000] [--d-centre 0.35] [--seuil 0.88] [--couche oa,moissons]
        appuis objectifs pour les notes d'un agent (methodologie.md) :
        position (d, constellation, cellule : note « distance ») ; art_anterieur : les k plus proches dans la zone du centre
        (d ≤ d_centre), par le sens et par les mots à tour de rôle (voie, part_mots) ; presence : meilleur score dans la zone, nombre de points au-dessus du seuil (0,88
        pour une idée lue par la requête adaptée, 0,6 sinon) ; couverture : le titre qui porte le plus des mots de l'idée,
        meilleur score toutes zones (note V) ; actualite : années des N plus proches toutes zones, part des trois dernières
        années à côté de la même part pour toute la couche (note A) ; voisinage : constellations et thèmes de ces N.
  ponts : voir plus bas (candidats lointains, pont déjà fait, trou, chaîne vers le problème).
        CE QUE VALENT CES NOMBRES : une ressemblance de codes de 48 octets (fidélité dans base.log : ~57 % des 10 vrais
        plus proches retrouvés) dit « ces textes parlent de choses voisines », rien de plus. Ce n'est ni un mécanisme
        (note M), ni une preuve de virginité : la zone du centre ne contient que les couches lues (publications OpenAlex
        gardées, moissons), sans brevets ni savoir des desks. Ce sont des pistes à lire et à juger par un agent ; chaque
        réponse le rappelle dans son champ « lecture ». Les sujets rédigés ne sont pas comptés comme art antérieur
        (couches par défaut : oa, moissons). Tout ce qui précède parle des publications ; les moissons sont à part, sous leur
        nom (autres_couches : art_anterieur et presence, sans seuil ni compte) : elles ne changent ni couverture ni état ;
        --seuil ne vaut que pour la première couche. ponts et chemin ne lisent qu'une couche, oa. La zone du centre est
        rassemblée une fois puis gardée par le service.
  liens [--etapes kmeans,ranger,graphe,couches,mesures] [--couche moissons]
        construit l'index, le graphe des voisins et les micro-thèmes (cosmos/liens.py : méthode, format, fichiers).
        Reprenable : relancer la même commande jusqu'à « étape mesures » dans liens.log. Arrêter le service avant.
  Avec l'index (liens/ construit et accordé aux codes), oa n'est plus balayé : chaque requête ne lit que les groupes de
  sens les plus proches (au moins POINTS_SONDES points éligibles par requête et par constellation ; segment « qualité »
  seul quand --cites-min ≥ CITES_PISTE). --exact : balayage complet, la référence (rappel mesuré dans liens.log).
  voisins W123 [--graphe]                  recherche par l'index ; --graphe (k ≤ 16, sans filtre) : lus dans le graphe
                                           précalculé (version 1 : rappel 0,82 ; version 2, une fois vérifiée : ~0,95 ;
                                           liens.log), ~0,2 ms par point
  --richesse-min B (filtre des titres vides) : ne garde que les publications oa dont le titre porte au moins B bits
        d'information (liens.etape_richesse : somme des log2(N/compte) de ses mots hors des 300 plus fréquents). Actif
        par défaut, au seuil RICHESSE_PISTE, pour chercher, ponts, chemin, mesurer (on part d'un texte) ; inactif pour
        voisins, point, groupe, region (on part d'un point). 0 le lève, une valeur l'impose. La réponse porte
        « filtre_richesse » : actif, seuil, écartés (publications qui seraient entrées dans la réponse sans lui).
        Un titre pauvre cité au moins RICHESSE_GARDE_CITES fois (100) est gardé (« Convex Optimization ») :
        « gardes_si_cites_au_moins » dans la réponse. RICHESSE_PISTE est défini ici seulement ; le langage et le
        manifeste le lisent ici. mesurer écarte aussi, quel que soit leur nombre de citations, les titres d'un seul mot
        (« Preface ») : jamais un antécédent, jamais le titre qui porte les mots d'une idée.
  groupe G123 [--k 10]                     un micro-thème : taille, constellation, thème, années, représentants, groupes
                                           voisins (ressemblance des centres, liens point à point du graphe)
  centre ["texte"|W123|S12|G7]             vecteur réduit (D nombres, norme 1, avant « echelle ») et nom du centre ;
                                           sans argument, le centre de la carte. Contrat avec l'affichage :
                                           {"commande":"centre","centre":{"nom":…,"vecteur":[…]}}
  chemin DEPART ARRIVEE [--cites-min 5] [--etapes-max 6]   (W/S/M/G, texte, ou « centre »)
        la chaîne de publications réelles DEPART → … → ARRIVEE dont le maillon le plus faible est le plus fort (2 à 6
        maillons), avec la force de chaque maillon, le maillon faible, force_ideale, et ce que le graphe dit de chaque
        passage (groupes, liens point à point). Méthode : viviers = les 48 plus proches de A, de B et de 7 points
        répartis sur l'arc A → B ; programme dynamique « goulot » sur le vivier, puis la plus forte en somme.
  ponts "problème"… [--mecanisme "même idée sans les mots de l'énergie"]… [--k 10] [--d-min 0.5] [--cites-min 5]
        [--chaines 3]  candidats lointains cherchés par les mécanismes (sinon par le problème) ; pour chacun le pont
        déjà fait (la publication qui ressemble au candidat ET au problème), trou = 1 − pont / pont_idéal, score =
        ressemblance × trou, et la chaîne vers le problème pour les meilleurs (voir « lecture » de la réponse).
  --centre "texte"|W123|S12|G7 (toutes les requêtes) : d_min, d_max, zone du centre (mesurer) et le champ « d_centre »
        des fiches se mesurent depuis ce centre : ressemblance au centre convertie en distance par l'étalon appris
        sur le centre de la carte (liens/etalon_d.npz ; corrélation et écart dans liens.log). Le champ « d » reste
        celui de la carte.
  Autre dossier de moteur (essais pendant un passage) : variable d'environnement COSMOS_MOTEUR=chemin. Le service
  rend son dossier ; la ligne de commande calcule elle-même si ce n'est pas le sien.
  Options des requêtes : --local (ne pas passer par le service), --port, --processeur, --budget-go, --exact, --centre.
  Une requête passe par le service s'il tourne, sinon le calcul est fait sur place. Sortie : une ligne JSON.
  --cites-min est appliqué exactement sur les publications OpenAlex (citations relues dans places/).

SERVICE : POST http://127.0.0.1:8788/ (Content-Type: application/json), corps {"commande": "chercher",
  "textes": [...], "k": 20, "par": "cat", "cat": ["vivant"], "d_min": 0.3, ...} : mêmes noms que les options, tirets
  remplacés par « _ », listes pour cat et couche. Bornes : 64 textes, 2000 caractères par texte, k ≤ 200,
  10 000 résultats par demande, corps ≤ 256 Ko. Aucun chemin de fichier n'est accepté.
"""
import bisect
import contextlib
import copy
import glob
import itertools
import json
import math
import os
import re
import sys
import threading
import time

try:
    import numpy as np
except ModuleNotFoundError as e:
    if __name__ != '__main__':
        raise
    import portable
    portable.bibliotheque_absente(e, sens=True)

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ['HF_HUB_OFFLINE'] = '1'                              # les modèles sont sur le disque : aucun appel au réseau
os.environ.setdefault('TRANSFORMERS_OFFLINE', '1')
import portable  # noqa: E402
from outils import CACHE, RACINE, REGLAGES, Modele, cellules, lire_sujets, lire_themes, note, perime, texte_sujet  # noqa: E402

os.chdir(RACINE)
sys.modules.setdefault('moteur', sys.modules[__name__])        # liens.py importe « moteur » : le même module, pas une copie
EDITION = portable.edition_du_moteur(os.path.join(CACHE, 'moteur'))     # une édition portable, lue quand les données complètes ne sont pas là
MOTEUR = os.path.abspath(os.path.join(EDITION, 'moteur') if EDITION else os.environ.get('COSMOS_MOTEUR') or os.path.join(CACHE, 'moteur'))   # autre dossier : essais
F_RED = os.path.join(MOTEUR, 'reduction.npz')
F_THEMES = os.path.join(MOTEUR, 'themes.json')
PLACES = os.path.join(CACHE, 'places')
F_CARTE = os.path.join(MOTEUR, 'carte.npz') if EDITION else os.path.join(CACHE, 'carte.pt')
F_ELEVE_PT = os.path.join(MOTEUR, 'eleve.npz') if EDITION else os.path.join(CACHE, 'eleve.pt')
F_ADAPT = os.path.join(MOTEUR, 'adaptateur.npz')               # adaptateur de requête (moteur.py adaptateur)
FORMES_REQUETE = ('adaptee', 'grand')                           # chercher : requête ramenée vers les codes oa, ou telle quelle
TITRES_ADAPT_MIN = 1000                                         # adaptateur : titres d'apprentissage au moins
F_IDS = os.path.join(CACHE, 'gardes_ids.npy')
F_MOISSONS = os.path.join(CACHE, 'moissons.parquet')
CLES = [c['cle'] for c in REGLAGES['constellations']]
COUCHES = ['oa', 'sujets', 'moissons']
PREFIXE = {'oa': 'W', 'sujets': 'S', 'moissons': 'M'}
PORT = 8788
DIMS = [16, 24, 32, 48, 64]
# colonnes d'une couche (en plus de « code ») : type numpy, valeurs par ligne
COLONNES = {'dir': ('<i2', 3), 'd': ('<u2', 1), 'cellule': ('<u4', 1), 'cat': ('u1', 1), 'an': ('u1', 1),
            'cites': ('u1', 1), 'theme': ('<u2', 1), 'id': ('<u8', 1), 'ex': ('<u2', 1)}
FILTRES = ['d', 'cat', 'an', 'cites']                          # à demeure sur la carte graphique en priorité
SANS_SIGNE = {'d': 0xFFFF, 'theme': 0xFFFF, 'ex': 0xFFFF}       # colonnes vues comme int16 par torch : à remettre positives
RELIRE_MAX = 1000                                              # chercher --relire : titres relus au plus, en tout, par demande
RELIRE_MESURE = ('Mesuré le 22/12/2026 sur 100 publications redites en question de recherche, cherchées sur toute la carte : la publication est '
                 'dans les 10 premières lignes 2 fois avec --mots seul, 7 fois avec --relire 100 (écart +5, de +1 à +10), 11 fois avec '
                 '--relire 400 (+9, de +4 à +15). Dans la zone du centre seule, gain non démontré avec 100 ou 400 titres ; avec 1 000, 9 fois '
                 'contre 3 (+6, de +1 à +12), à confirmer sur d\'autres textes. Elle n\'est pas parmi les titres lus 92 fois '
                 'sur 100 avec 100 titres, 87 avec 400 : ne prouve jamais qu\'une idée est neuve. Temps en plus par idée, sur '
                 'processeur : 6 s pour 100 titres, 23 s pour 400.')
BORNES = {'textes': 64, 'longueur': 2000, 'k': 200, 'resultats': 10000, 'corps': 1 << 18}
LOT_REQUETES = 32                                              # requêtes traitées ensemble par parcours des codes
REQUETES = ['situer', 'chercher', 'titre', 'voisins', 'region', 'point', 'etat', 'mesurer', 'ponts', 'chemin', 'centre', 'groupe']
COUCHES_PREUVE = ['oa', 'moissons']                            # les sujets rédigés ne sont pas de l'art antérieur ; ponts, chemin : la première codée
AUTRES_K = 5                                                   # autres couches (dire_a_part) : résultats rendus au plus ; plus : --couche X
MARGE_ZONE = 0.15                                              # autre centre : marge sur la ressemblance des centres de groupes
CITES_PISTE = 5                                                # ponts, chemin : citations minimales d'une publication proposée
#                                                                (écarte les titres sans contenu : brèves, éditoriaux, notices)
RICHESSE_PISTE = 16.0                                          # seuil par défaut du filtre de richesse : bits d'information
#                                                                minimaux du titre (oa ; liens.etape_richesse). LE SEUL ENDROIT
#                                                                où il est défini : le langage et le manifeste le lisent ici.
SEUIL_PRESENCE = {'adaptee': 0.88, 'grand': 0.6, 'moissons': None}   # mesurer : « au-dessus du seuil ». 0,88 avec la requête adaptée :
#                                                                4 % des idées connues n'ont rien d'aussi proche, 27 % des autres
#                                                                (_revue/_controle_couverture.py) ; 0,6 comptait tout le monde.
#                                                                Moissons : aucun seuil. Mesuré le 23/12/2026 sur 1 250 000
#                                                                fiches : le plus grand qui garde 48 idées connues sur 50 (0,68)
#                                                                laisse aussi passer 95 autres idées sur 100. À remesurer une
#                                                                fois la couche complète.
COUVERTURE_CONNUE = {'sens': 0.45, 'sens et mots': 0.60}        # un titre porte au moins cette part des mots d'une idée : connue.
#                                                                Chercher aussi par les mots ramène des titres qui en partagent
#                                                                beaucoup : à 45 %, 24 idées neuves sur 100 passaient pour connues ;
#                                                                0,60 = plus petit seuil qui remplit la règle écrite avant la mesure
#                                                                (_revue/_deux_voies.py).
COUVERTURE_NEUVE = 0.45                                        # peut-être neuve : aucun titre n'en porte autant, et rien de proche
LECTURE_COUVERTURE = {
    'connue': 'un titre de la zone du centre porte à lui seul au moins %d %% des mots de l\'idée : peut-être la même idée, lire ce titre',
    'peut-être neuve': 'dans la zone du centre, aucun titre proche ni par les mots ni par le score (0,88) : ne prouve pas que l\'idée est neuve ; chercher hors de la carte',
    'indécis': 'des publications proches ou des titres qui partagent une partie des mots : ne prouve rien, lire les titres'}
#                                                                Vaut pour une idée COURTE, dite comme un titre. Sur 41 phrases de
#                                                                chasseurs (_revue/_trois_etats.py) : 35 indécises, 5 « peut-être
#                                                                neuve » dont une déjà faite, 1 « connue ».
COUVERTURE_TITRES = 100                                        # titres lus par idée dans la zone du centre (et autant partout)
RICHESSE_ACTIVE = ('chercher', 'ponts', 'chemin', 'mesurer')   # filtre actif par défaut (on part d'un texte) ; inactif pour
#                                                                voisins, point, groupe, region (on part d'un point). Inverser :
#                                                                richesse_min = 0 (lever) ou un seuil (imposer).
RICHESSE_GARDE_CITES = 100                                     # décidé le 21/12/2026 (relecture) : un titre pauvre cité au
#                                                                moins autant de fois n'est pas écarté (« Convex Optimization »,
#                                                                56 178 citations, 15,5 bits). None : règle d'avant. Mesures :
#                                                                brut/_cosmos/moteur/liens.log. Octet des citations : approché
#                                                                (100 → 96 à 106).


def pauvres(torch_ou_np, richesse, cites, seuil):
    """Titres écartés par le filtre de richesse : moins de seuil demi-bits, et (règle RICHESSE_GARDE_CITES) pas assez cités.
    richesse, cites : octets (tenseurs ou tableaux numpy) ; cites peut être None (couche sans citations)."""
    p = richesse < seuil
    if RICHESSE_GARDE_CITES and cites is not None:
        p = p & (cites < int(octet_cites(RICHESSE_GARDE_CITES)))
    return p


def pour_couche(Z, nom):
    """Requêtes vues par une couche. Z : (m, D), les mêmes pour toutes ; ou (m, 2, D) = [adaptées, pour les codes de
    l'élève (oa) ; telles quelles, pour ceux du grand modèle (sujets, moissons)]. torch ou numpy. Voir lire_requetes."""
    return Z if Z.ndim == 2 else Z[:, 0 if nom == 'oa' else 1]


LECTURE = ('Scores = ressemblance de codes de sens de 48 octets (≈ cosinus, 1 = même sens) : une piste à lire et à juger, '
           'pas une preuve de mécanisme ni de virginité. Seules les couches lues sont couvertes (publications OpenAlex gardées, '
           'moissons) : ni brevets, ni pratique des desks. Un score haut dit « proche », pas « sensé » : un texte sans aucun sens '
           'ressemble à 0,90 à des titres sans aucun sens (« avertissements » le signale quand les mots sont inconnus).')
LECTURE_ADAPTEE = (' Couche oa : requête adaptée (« adaptateur »), qui rend le code qu\'aurait une publication portant ce texte pour '
                   'titre ; une publication précise peut manquer dans les premiers résultats : pour un titre connu, prendre '
                   '« titre ».')
LECTURE_AUTRES = (' autres_couches : une liste par autre couche lue, avec ses propres scores. Ils ne se comparent pas d\'une couche '
                  'à l\'autre : 0,80 est haut pour une moisson, bas pour une publication. Lire chaque liste pour elle-même.')
LECTURE_RELUE = (' Liste relue : triée par score_relu, ressemblance entre l\'idée et le titre lus en entier par le modèle. Une '
                 'publication qui dit la même chose peut manquer.')


def go(x):
    return round(float(x) / 1e9, 3)


def normer(Z):
    """Vecteurs de norme 1 (torch ou numpy), en float32. La norme est faite en 64 bits : l'ordre des additions, qui change d'une machine à l'autre,
    ne se voit plus dans le résultat."""
    if isinstance(Z, np.ndarray):
        X = Z.astype(np.float64)
        return (X / np.maximum(np.sqrt((X * X).sum(-1, keepdims=True)), 1e-12)).astype(np.float32)
    X = Z.double()
    return (X / (X * X).sum(-1, keepdim=True).sqrt().clamp(min=1e-12)).float()


def cosinus(A, b):
    """A @ b en float32 (torch ou numpy), les sommes faites en 64 bits : deux points au même code ont la même ressemblance, et toute machine la même."""
    if isinstance(A, np.ndarray):
        return (A.astype(np.float64) @ np.asarray(b).astype(np.float64)).astype(np.float32)
    return (A.double() @ (A.new_tensor(b) if isinstance(b, np.ndarray) else b).double()).float()


def octet_annee(a):
    a = np.asarray(a, dtype=np.int64)
    return np.where((a >= 1871) & (a <= 2125), a - 1870, 0).astype(np.uint8)


def octet_cites(c):
    c = np.maximum(np.asarray(c, dtype=np.float64), 0)
    return np.minimum(255, np.floor(12 * np.log2(1 + c))).astype(np.uint8)


def largeur(nom, D):
    """Octets par ligne d'une colonne."""
    if nom == 'code':
        return D
    t, n = COLONNES[nom]
    return np.dtype(t).itemsize * n


def vue_signee(a):
    """Tableau numpy -> même octets en type signé (torch ne calcule pas sur uint16/32/64)."""
    a = np.asarray(a)
    return a.view({np.dtype('uint16'): np.int16, np.dtype('uint32'): np.int32, np.dtype('uint64'): np.int64}.get(a.dtype, a.dtype))


MEMOIRE_MODELE = 3_500_000_000                                 # ce que le grand modèle ajoute sur le processeur : une recherche passe de 1,1 à 4,0 Go de mémoire vive (24/12/2026)


ram_libre = portable.ram_libre                                 # octets de mémoire vive libres, avec ou sans psutil


def ram_processus():
    try:
        import psutil
        return psutil.Process().memory_info().rss
    except ImportError:
        return None


def memoire_gpu(torch):
    """(libre retenu, libre selon torch, libre selon nvidia-smi ou None, total). Sous Windows (WDDM), torch peut
    annoncer libre la mémoire prise par les autres programmes : on retient le plus prudent des deux."""
    import subprocess
    libre_t, total = torch.cuda.mem_get_info()
    libre_s = None
    try:
        r = subprocess.run(['nvidia-smi', '--query-gpu=memory.used,memory.total', '--format=csv,noheader,nounits'],
                           capture_output=True, text=True, timeout=10)
        pris, tot = (int(x) for x in r.stdout.strip().splitlines()[0].split(','))
        libre_s = (tot - pris) * (1 << 20)
    except Exception:
        pass
    return (min(libre_t, libre_s) if libre_s is not None else libre_t), libre_t, libre_s, total


def marque(chemin):
    """[octets, date en nanosecondes] : change dès que le fichier est réécrit ; None s'il n'existe pas."""
    return [os.path.getsize(chemin), os.stat(chemin).st_mtime_ns] if os.path.exists(chemin) else None


def date_fichier(chemin):
    return time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(os.path.getmtime(chemin))) if os.path.exists(chemin) else None


def remplacer(source, cible):
    """os.replace qui patiente : sous Windows, un autre programme peut lire la cible à cet instant."""
    for essai in range(40):
        try:
            os.replace(source, cible)
            return
        except PermissionError:
            if essai == 39:
                raise
            time.sleep(0.25)


def ecrire_json(chemin, objet):
    with open(chemin + '.tmp', 'w', encoding='utf-8') as f:
        json.dump(objet, f, ensure_ascii=False, separators=(',', ':'))
    remplacer(chemin + '.tmp', chemin)                         # le fichier n'apparaît que complet (40 essais espacés de 0,25 s)


def ecrire_themes():
    import torch
    liste = torch.load(F_CARTE, weights_only=True, map_location='cpu')['themes']
    themes = lire_themes()
    champs = REGLAGES['champs_openalex']
    ecrire_json(F_THEMES, {'noms': [None] + [themes[t]['nom'] for t in liste], 'ids': [None] + list(liste),
                           'cat': [None] + [CLES.index(champs.get(themes[t]['champ'], 'humain')) for t in liste]})


# ---------------------------------------------------------------- les modèles, sur l'appareil choisi
def lire_poids(torch, chemin, mappe=False):
    """carte.pt ou eleve.pt ; sur une édition portable, venue d'ailleurs, les mêmes nombres dans un .npz, qui ne peut pas porter de programme."""
    return portable.lire_poids(chemin) if chemin.endswith('.npz') else torch.load(chemin, weights_only=True, map_location='cpu', mmap=mappe)


class Eleve:
    """L'élève (eleve.py) sur la carte graphique ou le processeur. Même calcul que eleve.Lecteur, qui ne sait
    que la carte graphique. Les poids sont posés sans être d'abord tirés au hasard : la mémoire n'est prise qu'une fois."""

    def __init__(self, appareil, mappe=False):
        """mappe (processeur) : poids lus dans le fichier mappé, page par page (1 Go, presque tout en vecteurs de mots)."""
        import torch
        from eleve import fabriquer
        self.torch, self.appareil = torch, appareil
        e = lire_poids(torch, F_ELEVE_PT, mappe)
        with torch.device('meta'):
            self.mod = fabriquer(torch, e['vocabulaire'], len(e['themes']), e['dim'])
        self.mod.load_state_dict(e['etat'], assign=True)
        self.mod = self.mod.to(appareil).eval()
        self.themes = e['themes']
        self.rang = {t: i + 1 for i, t in enumerate(self.themes)}
        del e

    def lire_jetons(self, X, T=None, lot=4096):
        torch = self.torch
        X = torch.from_numpy(np.asarray(X).astype(np.int64))
        T = torch.zeros((len(X), 3), dtype=torch.int64) if T is None else torch.from_numpy(np.asarray(T, dtype=np.int64))
        sorties = []
        with torch.inference_mode():
            for a in range(0, len(X), lot):
                v = self.mod(X[a:a + lot].to(self.appareil, non_blocking=True), T[a:a + lot].to(self.appareil, non_blocking=True))
                sorties.append(torch.nn.functional.normalize(v, dim=-1))
        return torch.cat(sorties) if sorties else torch.zeros((0, 1024), device=self.appareil)


def charger_grand(appareil):
    """Le grand modèle de langue (outils.Modele) sur l'appareil choisi ; Modele seul se met d'office sur la carte."""
    import torch
    from transformers import AutoModel, AutoTokenizer
    m = Modele.__new__(Modele)
    m.torch, m.appareil = torch, appareil
    ici = portable.modele_ici(REGLAGES['modele'])
    m.tok = AutoTokenizer.from_pretrained(ici)
    m.mod = AutoModel.from_pretrained(ici, dtype=torch.float16 if appareil == 'cuda' else torch.float32,
                                      use_safetensors=True).to(appareil).eval()
    m.dim = m.mod.config.hidden_size
    m.prefixe = REGLAGES.get('modele_prefixe', '')
    m.moyenne = REGLAGES.get('modele_regroupement', 'tete') == 'moyenne'
    return m


class Placeur:
    """Distance, direction et constellation d'un vecteur recentré : même calcul que carte.Carte.placer
    (vecteurs du grand modèle, sans thème connu), sur l'appareil choisi. Rend aussi les 3 thèmes les plus ressemblants."""

    def __init__(self, torch, appareil):
        from carte import fabriquer_boussole
        self.torch = torch
        k = lire_poids(torch, F_CARTE)
        self.c, self.m_r, self.V, self.mu = (k[x].float().to(appareil) for x in ('centre', 'm_r', 'V', 'mu'))
        self.boussole = fabriquer_boussole(torch)
        self.boussole.load_state_dict(k['boussole'])
        self.boussole = self.boussole.to(appareil).eval()
        self.cat_theme, self.Xt = k['cat_theme'].long().to(appareil), k['Xt'].float().to(appareil)
        self.bas, self.haut = k['bas'], k['haut']

    def placer(self, X):
        torch, F = self.torch, self.torch.nn.functional
        with torch.inference_mode():
            s = X @ self.c
            R = F.normalize(X - s[:, None] * self.c, dim=-1)
            D = F.normalize(self.boussole(F.normalize((R - self.m_r) @ self.V, dim=-1)), dim=-1)
            d = (((1 - s) - self.bas) / (self.haut - self.bas)).clamp(0, 1)
            th = (X @ self.Xt.T).topk(3, dim=1).indices + 1
            cat = self.cat_theme[th[:, 0]]
        return d.cpu().numpy(), D.cpu().numpy(), cat.cpu().numpy(), th.cpu().numpy()


class Reduction:
    """Vecteur de 1024 nombres (norme 1) -> D nombres -> D octets signés."""

    def __init__(self):
        if not os.path.exists(F_RED):
            raise SystemExit('pas de réduction : lancer « moteur.py base »' if os.path.exists(F_ELEVE_PT) else portable.RIEN_ICI)
        z = np.load(F_RED)
        self.V, self.echelle = z['V'].astype(np.float32), z['echelle'].astype(np.float32)
        self.normaliser, self.D = bool(z['normaliser']), int(z['V'].shape[1])
        self.tableau = json.loads(str(z['tableau']))
        self.date = date_fichier(F_RED)
        # empreinte du contenu (pas de la date : une copie identique du fichier change la date, pas les axes)
        import hashlib
        self.empreinte = hashlib.md5(self.V.tobytes() + self.echelle.tobytes() + bytes([self.normaliser])).hexdigest()
        self._t = {}

    def _tenseurs(self, torch, appareil):
        cle = str(appareil)
        if cle not in self._t:
            self._t[cle] = (torch.from_numpy(self.V).to(appareil), torch.from_numpy(self.echelle).to(appareil))
        return self._t[cle]

    def reduire(self, torch, X):
        V, _ = self._tenseurs(torch, X.device)
        Z = X.float() @ V
        return torch.nn.functional.normalize(Z, dim=-1) if self.normaliser else Z

    def coder(self, torch, X):
        _, e = self._tenseurs(torch, X.device)
        return (self.reduire(torch, X) / e).round().clamp(-127, 127).to(torch.int8)

    def decoder(self, torch, C, exact=False):
        """exact : pour un point qui devient une requête ; la norme se calcule en 64 bits, donc le vecteur est le même sur toute machine."""
        _, e = self._tenseurs(torch, C.device)
        Z = C.float() * e
        if exact and self.normaliser:
            return normer(Z)
        return torch.nn.functional.normalize(Z, dim=-1) if self.normaliser else Z

    def requete(self, torch, Z):
        """Vecteur réduit -> requête à multiplier par les codes bruts : score = requete · code ≈ Z · Z_point."""
        _, e = self._tenseurs(torch, Z.device)
        return Z * e


# ---------------------------------------------------------------- étape « base » : réduction et fidélité
def base_cmd(a):
    import torch
    from transformers import AutoTokenizer
    from eleve import indices_themes, jetons, lire_exemples
    os.makedirs(MOTEUR, exist_ok=True)
    journal = open(os.path.join(MOTEUR, 'base.log'), 'w', encoding='utf-8')

    def dire(*x):
        note(*x)
        print(time.strftime('[%H:%M:%S]'), *x, file=journal, flush=True)

    appareil = 'cuda' if torch.cuda.is_available() and not a.processeur else 'cpu'
    torch.set_num_threads(a.fils)
    t0 = time.time()
    el = Eleve(appareil)
    textes, sujets = lire_exemples()
    n = len(textes)
    ordre = np.random.default_rng(11).permutation(n)
    nq, nb, na = 2000, min(a.nb_base, n // 3), min(a.nb_ajust, n // 3)
    i_req, i_base, i_ajust = ordre[:nq], ordre[nq:nq + nb], ordre[nq + nb:nq + nb + na]
    tok = AutoTokenizer.from_pretrained(REGLAGES['modele'])
    dire('%d exemples ; ACP sur %d, base de %d, %d requêtes tenues à l\'écart ; élève sur %s' % (n, na, nb, nq, appareil))

    def vecteurs(idx):
        for b in range(0, len(idx), 32768):
            j = idx[b:b + 32768]
            X = jetons(tok, [textes[i] for i in j])
            T = indices_themes([sujets[i] for i in j], el.rang)
            yield el.lire_jetons(X, T).float().cpu()

    M = torch.zeros((1024, 1024), dtype=torch.float64)
    for v in vecteurs(i_ajust):
        M += (v.T @ v).double()
    valeurs, axes = torch.linalg.eigh(M / na)
    rang_v = valeurs.argsort(descending=True)
    valeurs, V = valeurs[rang_v], axes[:, rang_v[:max(DIMS)]].float().contiguous()
    part = (valeurs.cumsum(0) / valeurs.sum()).numpy()
    Bv = torch.cat([v.half() for v in vecteurs(i_base)])
    Qv = torch.cat(list(vecteurs(i_req)))
    dire('vecteurs de l\'élève : %.0f s' % (time.time() - t0))

    def plus_proches(Q, Bm, k=100, lot=50000):
        meil_v = meil_i = None
        for b in range(0, len(Bm), lot):
            S = Q @ Bm[b:b + lot].float().T
            v, i = S.topk(min(k, S.shape[1]), dim=1)
            i = i + b
            if meil_v is not None:
                v, i = torch.cat([meil_v, v], 1), torch.cat([meil_i, i], 1)
                t = v.topk(k, dim=1)
                v, i = t.values, i.gather(1, t.indices)
            meil_v, meil_i = v, i
        return meil_i

    def part_retrouvee(vrai, trouve, k, sur=None):
        sur = sur or k
        return float((vrai[:, :k, None] == trouve[:, None, :sur]).any(-1).float().mean())

    vrai = plus_proches(Qv, Bv)
    Zb_tout = torch.cat([(Bv[b:b + 50000].float() @ V) for b in range(0, len(Bv), 50000)])
    Zq_tout = Qv @ V
    tableau = []
    dire('fidélité : part des plus proches voisins du vecteur complet retrouvés avec le code')
    dire('   D  normalisé  variance |  10 (réel)  10 (octet)  100 (octet)  10 parmi 100')
    for D in DIMS:
        for norm in (False, True):
            Zb, Zq = Zb_tout[:, :D], Zq_tout[:, :D]
            if norm:
                Zb, Zq = torch.nn.functional.normalize(Zb, dim=-1), torch.nn.functional.normalize(Zq, dim=-1)
            reel = plus_proches(Zq, Zb)
            echelle = torch.from_numpy(np.quantile(Zb.abs().numpy(), 0.9999, axis=0).astype(np.float32) / 127).clamp(min=1e-6)
            C = (Zb / echelle).round().clamp(-127, 127)
            octet = plus_proches(Zq * echelle, C)
            ligne = {'D': D, 'normaliser': norm, 'variance': round(float(part[D - 1]), 4),
                     'r10_reel': round(part_retrouvee(vrai, reel, 10), 4), 'r10': round(part_retrouvee(vrai, octet, 10), 4),
                     'r100': round(part_retrouvee(vrai, octet, 100), 4), 'r10_dans_100': round(part_retrouvee(vrai, octet, 10, 100), 4),
                     'echelle': echelle.tolist()}
            tableau.append(ligne)
            dire('  %2d  %-9s  %8.3f |  %9.3f  %10.3f  %11.3f  %12.3f' % (D, 'oui' if norm else 'non', ligne['variance'], ligne['r10_reel'],
                                                                         ligne['r10'], ligne['r100'], ligne['r10_dans_100']))

    def meilleur(D):
        return max((x for x in tableau if x['D'] == D), key=lambda x: x['r10'])

    if a.dim:
        choix = meilleur(a.dim) if a.dim in DIMS else sys.exit('--dim parmi %s' % DIMS)
        raison = 'imposé par --dim'
    else:
        g32, g48 = meilleur(32), meilleur(48)
        choix = g48 if g48['r10'] - g32['r10'] >= 0.05 else g32
        raison = 'gain de 48 sur 32 : %+.3f sur la part des 10 (seuil 0,05)' % (g48['r10'] - g32['r10'])
    D = choix['D']
    tmp = F_RED + '.tmp.npz'                                    # écrit à côté puis remplacé : une coupure ne laisse rien de tronqué
    np.savez(tmp, V=V[:, :D].numpy(), echelle=np.array(choix['echelle'], dtype=np.float32), normaliser=np.array(int(choix['normaliser'])),
             tableau=np.array(json.dumps([{k: v for k, v in x.items() if k != 'echelle'} for x in tableau])))
    remplacer(tmp, F_RED)
    dire('retenu : D = %d, lignes %s (%s) ; %d octets par point, %.1f Go pour 314,5 millions'
         % (D, 'normalisées' if choix['normaliser'] else 'non normalisées', raison, D, D * 314.5e6 / 1e9))
    ecrire_themes()
    dire('écrit %s et %s en %.0f s' % (F_RED, F_THEMES, time.time() - t0))


# ---------------------------------------------------------------- étape « codes » : tableaux plats par couche
class Tableaux:
    """Les colonnes d'une couche, en fichiers .npy mappés (écrits sur place, reprise possible)."""

    def __init__(self, dossier, n, D, neuf):
        from numpy.lib.format import open_memmap
        os.makedirs(dossier, exist_ok=True)
        mode = 'w+' if neuf else 'r+'
        self.t = {}
        for nom, (t, larg) in list(COLONNES.items()) + [('code', ('i1', D))]:
            forme = (n,) if larg == 1 else (n, larg)
            self.t[nom] = open_memmap(os.path.join(dossier, nom + '.npy'), mode=mode, dtype=t, shape=forme if neuf else None)
            assert self.t[nom].shape == forme, 'tableau %s de forme inattendue : relancer « codes »' % nom

    def ecrire(self, a, colonnes):
        for nom, v in colonnes.items():
            self.t[nom][a:a + len(v)] = v

    def vider(self):
        for t in self.t.values():
            t.flush()

    def fermer(self):
        self.vider()
        self.t = {}


def ouvrir_couche(nom, fichiers, red, neuf_force=False):
    """Index et tableaux d'une couche ; reprend si la liste des fichiers et la réduction n'ont pas changé."""
    dossier = os.path.join(MOTEUR, nom)
    f_index = os.path.join(dossier, 'index.json')
    n = sum(f['lignes'] for f in fichiers)
    signature = json.dumps([[f['k'], f['nom'], f['lignes'], f['octets']] for f in fichiers] + [red.D, red.normaliser, red.date])
    faits = []
    if os.path.exists(f_index) and not neuf_force:
        ancien = json.load(open(f_index, encoding='utf-8'))
        if ancien.get('signature') == signature:
            faits = ancien['faits']
        else:                                                   # « codes --fichiers N » sur un dossier plus complet : refus
            cle = lambda x: [x['k'], x['nom'], x['lignes'], x['octets']]                      # noqa: E731
            av = ancien.get('fichiers') or []
            meme_red = json.loads(ancien.get('signature') or '[0,0,0]')[-3:] == [red.D, red.normaliser, red.date]
            if meme_red and ancien.get('faits') and len(av) > len(fichiers) and [cle(x) for x in av[:len(fichiers)]] == [cle(x) for x in fichiers]:
                raise SystemExit('%s : ce dossier tient déjà %d fichiers codés ; un essai sur %d fichiers les effacerait. '
                                 'Essais dans un autre dossier : COSMOS_MOTEUR=brut/_cosmos/moteur_essai' % (nom, len(av), len(fichiers)))
    neuf = not faits
    if neuf and os.path.exists(f_index):
        note('%s : fichiers ou réduction changés depuis le dernier passage : tout est refait' % nom)
    index = {'couche': nom, 'n': n, 'D': red.D, 'signature': signature, 'fichiers': fichiers, 'faits': faits, 'date': None,
             'reduction_empreinte': getattr(red, 'empreinte', None)}
    if neuf:
        os.makedirs(dossier, exist_ok=True)
        if os.path.exists(f_index):
            remplacer(f_index, f_index + '.ancien')            # l'ancien index ne doit plus décrire les nouveaux tableaux
    return index, f_index, Tableaux(dossier, max(n, 1), red.D, neuf)


def codes_oa(a, red, appareil):
    import collections
    import concurrent.futures
    import pyarrow.parquet as pq
    import torch
    import carte
    sources = sorted(glob.glob('brut/openalex/works/*.parquet')) + ([carte.FRAIS] if os.path.exists(carte.FRAIS) else [])
    en_cours = glob.glob(os.path.join(PLACES, 'oa_*.tmp')) + glob.glob(os.path.join(PLACES, 'oa_*.parquet.tmp'))
    presents = sorted(int(os.path.basename(f)[3:7]) for f in glob.glob(os.path.join(PLACES, 'oa_[0-9][0-9][0-9][0-9].parquet')))
    if a.fichiers:
        presents = presents[:a.fichiers]
    elif en_cours:
        sys.exit('placement en cours (%d fichiers .tmp dans places/) : attendre la fin de « carte.py oeuvres »' % len(en_cours))
    manquent = sorted(set(range(len(sources))) - set(presents)) if not a.fichiers else []
    if manquent:
        note('%d fichiers d\'origine sans places/oa_NNNN.parquet (aucune publication gardée, ou pas encore placés) : %s…'
             % (len(manquent), ', '.join(map(str, manquent[:12]))))
    fichiers, debut = [], 0
    for k in presents:
        chemin = os.path.join(PLACES, 'oa_%04d.parquet' % k)
        lignes = pq.ParquetFile(chemin).metadata.num_rows
        fichiers.append({'k': k, 'nom': os.path.basename(chemin), 'source': os.path.basename(sources[k]), 'lignes': lignes,
                         'debut': debut, 'octets': os.path.getsize(chemin), 'date': date_fichier(chemin)})
        debut += lignes
    index, f_index, tab = ouvrir_couche('oa', fichiers, red)
    note('oa : %d fichiers, %d publications ; %d fichiers déjà faits' % (len(fichiers), index['n'], len(index['faits'])))
    from numpy.lib.format import open_memmap
    ids_gardes = np.load(F_IDS, mmap_mode='r')
    f_rang = os.path.join(MOTEUR, 'oa', 'gardes_rang.npy')
    neuf_rang = not index['faits'] or not os.path.exists(f_rang)
    rang_g = open_memmap(f_rang, mode='w+' if neuf_rang else 'r+', dtype=np.uint32, shape=(len(ids_gardes),) if neuf_rang else None)
    el = Eleve(appareil)
    num_theme = np.zeros(100000, dtype=np.int64)
    for t, r in el.rang.items():
        num_theme[int(t[1:])] = r
    faits = set(index['faits'])
    par_k = {f['k']: f for f in fichiers}
    taches = iter([(f['k'], sources[f['k']]) for f in fichiers if f['k'] not in faits])
    t0, fait, lignes_faites = time.time(), 0, 0
    with concurrent.futures.ProcessPoolExecutor(a.preparateurs, initializer=carte._preparateur_debut, initargs=(num_theme,)) as bassin:
        attente = collections.deque()

        def remplir():
            while len(attente) < a.preparateurs + 2:
                tache = next(taches, None)
                if tache is None:
                    return
                attente.append(bassin.submit(carte._preparer, tache))
        remplir()
        while attente:
            k, _, lots = attente.popleft().result()
            remplir()
            f = par_k[k]
            p = pq.read_table(os.path.join(PLACES, f['nom']), columns=['id', 'cellule', 'x', 'y', 'z', 'd', 'cat', 'annee', 'n', 'cites', 'theme'])
            ids = p.column('id').to_numpy()
            ids_lus = np.concatenate([col['id'] for col, _, _ in lots]) if lots else np.zeros(0, dtype=np.int64)
            if len(ids_lus) != len(ids) or not np.array_equal(ids_lus, ids):
                sys.exit('décalage dans %s : %d lignes relues, %d placées%s. Le fichier d\'origine a-t-il changé depuis le placement ?'
                         % (f['nom'], len(ids_lus), len(ids), '' if len(ids_lus) != len(ids) else ' (même nombre, id différents)'))
            codes = []
            for _, X, T in lots:
                V = el.lire_jetons(X, T)
                codes.append(red.coder(torch, V).cpu().numpy())
                del V
            col = lambda c: p.column(c).to_numpy()                # noqa: E731
            dbt = f['debut']
            tab.ecrire(dbt, {'code': np.concatenate(codes) if codes else np.zeros((0, red.D), np.int8),
                             'dir': np.stack([col('x'), col('y'), col('z')], axis=1), 'd': col('d'), 'cellule': col('cellule'),
                             'cat': col('cat'), 'an': octet_annee(col('annee')), 'cites': octet_cites(col('cites')), 'theme': col('theme'),
                             'id': ids.astype(np.uint64), 'ex': np.clip(col('n'), 0, 65535).astype(np.uint16)})
            place = np.minimum(np.searchsorted(ids_gardes, ids), len(ids_gardes) - 1)
            ok = np.asarray(ids_gardes[place]) == ids
            rang_g[place[ok]] = (dbt + np.arange(len(ids), dtype=np.int64)[ok] + 1).astype(np.uint32)
            tab.vider()
            rang_g.flush()
            index['faits'].append(k)
            index['date'] = time.strftime('%Y-%m-%d %H:%M:%S')
            ecrire_json(f_index, index)
            fait += 1
            lignes_faites += len(ids)
            if fait % 10 == 0 or not attente:
                dt = time.time() - t0
                note('oa : %d / %d fichiers faits — %d publications, %.0f par seconde' % (len(index['faits']), len(fichiers), lignes_faites, lignes_faites / dt))
    tab.fermer()
    del rang_g
    note('oa : terminé, %d publications codées' % index['n'])


def codes_petite(nom, red, appareil):
    """Sujets et moissons : vecteurs du grand modèle déjà sur le disque, même recentrage et même réduction."""
    import hashlib
    import pyarrow.parquet as pq
    import torch
    F = torch.nn.functional
    f_place = os.path.join(PLACES, nom + '.parquet')
    if not os.path.exists(f_place):
        note('%s : %s n\'existe pas encore, couche passée' % (nom, f_place))
        return
    source = marque(F_MOISSONS) if nom == 'moissons' else None      # avant toute lecture : refait pendant le passage, il ne correspondra plus
    p = pq.read_table(f_place).sort_by('rang')
    n = p.num_rows
    if nom == 'sujets':
        liste = lire_sujets()
        if len(liste) != n:
            sys.exit('sujets : %d dans la collecte, %d placés : relancer « carte.py sujets »' % (len(liste), n))
        idx = json.load(open(os.path.join(CACHE, 'vecteurs.json'), encoding='utf-8'))
        ou = {h: i for i, h in enumerate(idx['empreintes'])}
        lignes = [ou.get(hashlib.md5(texte_sujet(s).encode('utf-8')).hexdigest()) for s in liste]
        if None in lignes or idx.get('modele') != REGLAGES['modele']:
            sys.exit('sujets : vecteurs manquants dans vecteurs.npy : relancer « carte.py sujets »')
        E = np.load(os.path.join(CACHE, 'vecteurs.npy'), mmap_mode='r')[np.array(lignes)]
        annees = [int(s['date'][:4]) if s['date'][:4].isdigit() else 0 for s in liste]
        os.makedirs(os.path.join(MOTEUR, 'sujets'), exist_ok=True)
        ecrire_json(os.path.join(MOTEUR, 'sujets', 'titres.json'), {'noms': [s['nom'] for s in liste], 'refs': [s['id'] for s in liste]})
    else:
        f_vec = os.path.join(CACHE, 'moissons_vecteurs.npy')
        if not os.path.exists(f_vec):
            note('moissons : %s n\'existe pas encore, couche passée' % f_vec)
            return
        E = np.load(f_vec, mmap_mode='r')
        nb_m = pq.ParquetFile(F_MOISSONS).metadata.num_rows
        if len(E) != n or nb_m != n:
            sys.exit('moissons : %d vecteurs, %d placées, %d dans moissons.parquet : relancer « carte.py moissons »' % (len(E), n, nb_m))
        if perime(f_place, F_MOISSONS):                         # même nombre, mais peut-être d'autres lignes au même rang
            sys.exit('moissons : moissons.parquet a été refait après les places : relancer « carte.py moissons »')
        dates = pq.read_table(F_MOISSONS, columns=['date']).column('date').to_pylist()
        annees = [int(x[:4]) if x and x[:4].isdigit() else 0 for x in dates]
    k = torch.load(F_CARTE, weights_only=True, map_location='cpu')
    mu, Xt = k['mu'].float().to(appareil), k['Xt'].float().to(appareil)
    codes, themes = [], []
    with torch.inference_mode():
        for b in range(0, n, 65536):
            X = F.normalize(torch.from_numpy(np.asarray(E[b:b + 65536], dtype=np.float32)).to(appareil) - mu, dim=-1)
            codes.append(red.coder(torch, X).cpu().numpy())
            themes.append(((X @ Xt.T).argmax(1) + 1).cpu().numpy().astype(np.uint16))
    fichiers = [{'k': 0, 'nom': os.path.basename(f_place), 'source': nom, 'lignes': n, 'debut': 0,
                 'octets': os.path.getsize(f_place), 'date': date_fichier(f_place)}]
    index, f_index, tab = ouvrir_couche(nom, fichiers, red, neuf_force=True)
    col = lambda c: p.column(c).to_numpy()                       # noqa: E731
    tab.ecrire(0, {'code': np.concatenate(codes), 'dir': np.stack([col('x'), col('y'), col('z')], axis=1), 'd': col('d'),
                   'cellule': col('cellule'), 'cat': col('cat'), 'an': octet_annee(annees), 'cites': np.zeros(n, np.uint8),
                   'theme': np.concatenate(themes), 'id': col('rang').astype(np.uint64), 'ex': np.ones(n, np.uint16)})
    tab.fermer()
    index['faits'] = [0]
    index['date'] = time.strftime('%Y-%m-%d %H:%M:%S')
    index['source'] = source
    ecrire_json(f_index, index)
    note('%s : %d codés' % (nom, n))


def adaptateur_cmd(a):
    """Apprend l'adaptateur de requête (Moteur.requete_adaptee) : moindres carrés régularisés de [vecteur du grand modèle
    (1024), vecteur de l'élève aux 3 thèmes prédits (1024), 1] vers le code décodé de la publication, sur a.n titres oa
    tirés au hasard (titres riches si la richesse est calculée), 10 % tenus à l'écart pour la mesure. Écrit adaptateur.npz
    (W, et la réduction, l'élève, la carte pour lesquels il vaut) et une ligne dans adaptateur.log. ~6 min pour 200 000."""
    import pyarrow as pa
    import pyarrow.compute as pc
    import pyarrow.parquet as pq
    from eleve import jetons
    t0 = time.time()
    m = Moteur(processeur=a.processeur)
    if 'oa' not in m.couches:
        sys.exit('adaptateur : couche oa pas codée')
    torch, oa, red, dev = m.torch, m.couches['oa'], m.red, m.dev
    rich = m.index.richesse_lignes if m.index is not None else None
    rng = np.random.default_rng(11)
    fich = [f for f in oa.index['fichiers'] if f['lignes'] >= 100
            and os.path.exists(os.path.join(RACINE, 'brut', 'openalex', 'works', f['source']))]
    if not fich:
        sys.exit('adaptateur : aucun fichier d\'origine trouvé dans brut/openalex/works')
    par = max(50, min(1000, 2 * a.n // len(fich) + 1))
    lig, tit = [], []
    for j in rng.permutation(len(fich)):
        if len(lig) >= a.n:
            break
        f = fich[j]
        cand = np.arange(f['lignes'])
        if rich is not None:
            cand = np.flatnonzero(np.asarray(rich[f['debut']:f['debut'] + f['lignes']]) >= 2 * RICHESSE_PISTE)
        if not len(cand):
            continue
        pris = np.sort(rng.choice(cand, min(par, len(cand)), replace=False)) + f['debut']
        ids = {'W%d' % int(x): int(l) for x, l in zip(np.asarray(oa.mm['id'][pris]), pris)}
        tb = pq.read_table(os.path.join(RACINE, 'brut', 'openalex', 'works', f['source']), columns=['id', 'titre'])
        tb = tb.filter(pc.is_in(tb.column('id'), value_set=pa.array(list(ids))))
        for r in tb.to_pylist():
            if r['titre'] and r['id'] in ids and len(lig) < a.n:
                lig.append(ids.pop(r['id']))
                tit.append(r['titre'])
    n = len(lig)
    if n < TITRES_ADAPT_MIN:
        sys.exit('adaptateur : %d titres seulement' % n)
    note('adaptateur : %d titres tirés (%.0f s)' % (n, time.time() - t0))
    lig = np.array(lig, np.int64)
    el, tok, vers = m.eleve()
    nt = n - max(TITRES_ADAPT_MIN // 2, n // 10)                 # les derniers (d'autres fichiers) : tenus à l'écart
    AA, AY, tenus = 0.0, 0.0, []
    with torch.inference_mode():
        for b in range(0, n, 4096):
            x = m.lire_textes(tit[b:b + 4096]).float()
            m._textes.clear()
            _, _, _, th = m.placeur().placer(x)
            g = el.lire_jetons(jetons(tok, tit[b:b + 4096]), vers[np.asarray(th)]).float().to(dev)
            E = torch.cat([x, g, torch.ones((len(x), 1), device=dev)], 1)
            o = np.argsort(lig[b:b + 4096])
            Y = torch.empty((len(x), red.D), device=dev)
            Y[torch.from_numpy(o).to(dev)] = red.decoder(torch, torch.from_numpy(np.asarray(oa.mm['code'][lig[b:b + 4096][o]])).to(dev)).float()
            a_ = max(0, min(len(x), nt - b))                     # part de ce lot qui sert à apprendre
            if a_:
                AA += (E[:a_].T @ E[:a_]).double()
                AY += (E[:a_].T @ Y[:a_]).double()
            if a_ < len(x):
                tenus.append((E[a_:], Y[a_:], x[a_:]))
            if (b // 4096) % 10 == 0:
                note('adaptateur : %d / %d titres lus (%.0f s)' % (b + len(x), n, time.time() - t0))
        W = torch.linalg.solve(AA + 1e-5 * nt * torch.eye(len(AA), dtype=torch.float64, device=dev), AY).float()
        E, Y, x = (torch.cat([t[i] for t in tenus]) for i in range(3))
        apres = torch.nn.functional.cosine_similarity(torch.nn.functional.normalize(E @ W, dim=-1), Y).mean().item()
        avant = torch.nn.functional.cosine_similarity(red.reduire(torch, x).float(), Y).mean().item()
    f_tmp = F_ADAPT + '.tmp.npz'
    np.savez(f_tmp, W=W.cpu().numpy(), reduction=np.array(red.empreinte), eleve=np.array(date_fichier(F_ELEVE_PT)),
             carte=np.array(date_fichier(F_CARTE)), n=np.array(nt), cos_tenu=np.array(apres), cos_avant=np.array(avant),
             date=np.array(time.strftime('%Y-%m-%d %H:%M:%S')))
    remplacer(f_tmp, F_ADAPT)
    ligne = ('adaptateur : appris sur %d titres, %d tenus à l\'écart ; ressemblance de la requête au code de la publication '
             '(cos, réduits) %.4f sans adaptateur, %.4f avec ; %.0f s' % (nt, n - nt, avant, apres, time.time() - t0))
    note(ligne)
    with open(os.path.join(MOTEUR, 'adaptateur.log'), 'a', encoding='utf-8') as f:
        print(time.strftime('[%Y-%m-%d %H:%M:%S]'), ligne, file=f)


def codes_cmd(a):
    import torch
    red = Reduction()
    os.makedirs(MOTEUR, exist_ok=True)
    if not os.path.exists(F_THEMES):
        ecrire_themes()
    appareil = 'cuda' if torch.cuda.is_available() and not a.processeur else 'cpu'
    if appareil == 'cpu':
        torch.set_num_threads(a.fils)
    voulues = [c for c in (a.couche or 'sujets,moissons,oa').split(',') if c]
    for nom in voulues:
        if nom not in COUCHES:
            sys.exit('couche inconnue : %s' % nom)
    t0 = time.time()
    for nom in ('sujets', 'moissons'):
        if nom in voulues:
            codes_petite(nom, red, appareil)
    if 'oa' in voulues:
        codes_oa(a, red, appareil)
    note('codes : %.0f s' % (time.time() - t0))


# ---------------------------------------------------------------- recherche : fusion des meilleurs, bloc par bloc
def fusionner(torch, meil_s, meil_i, S, debut, g, k, limite=1 << 22):
    """meil_s, meil_i : (m, G, k) meilleurs scores (décroissants) et lignes, par requête et par groupe.
    S : scores (m, B) d'un bloc commençant à la ligne « debut » ; g : groupe de chaque ligne (B) ou None.
    Seuls les points qui battent le k-ième actuel de leur groupe sont gardés ; le premier bloc passe par topk."""
    m, G, _ = meil_s.shape
    dev = S.device
    seuil = meil_s[:, :, k - 1].to(S.dtype)                     # valeurs venues de S : exactes dans son type
    cand = S > (seuil if G == 1 else seuil[:, g])
    nb = int(cand.sum())
    if nb == 0:
        return
    if nb > limite:
        kk = min(k, S.shape[1])
        q_l, g_l, v_l, p_l = [], [], [], []
        for c in range(G):
            Sc = S if G == 1 else S.masked_fill((g != c)[None, :], float('-inf'))
            v, p = Sc.topk(kk, dim=1)
            q_l.append(torch.arange(m, device=dev)[:, None].expand(m, kk).reshape(-1))
            g_l.append(torch.full((m * kk,), c, device=dev, dtype=torch.long))
            v_l.append(v.reshape(-1))
            p_l.append(p.reshape(-1))
        q, gg, v, p = torch.cat(q_l), torch.cat(g_l), torch.cat(v_l), torch.cat(p_l)
        garde = torch.isfinite(v)
        q, gg, v, p = q[garde], gg[garde], v[garde], p[garde]
    else:
        q, p = cand.nonzero(as_tuple=True)
        v = S[q, p]
        gg = g[p] if G > 1 else torch.zeros_like(q)
    fin = torch.isfinite(meil_s)
    eq, eg, _ = fin.nonzero(as_tuple=True)
    tq, tg = torch.cat([eq, q]), torch.cat([eg, gg.long()])
    tv, ti = torch.cat([meil_s[fin], v.float()]), torch.cat([meil_i[fin], p.long() + debut])
    cle = tq * G + tg
    o1 = torch.sort(tv, descending=True, stable=True).indices   # par score, puis (stable) par groupe
    o = o1[torch.sort(cle[o1], stable=True).indices]
    cle_t = cle[o]
    rang = torch.arange(len(o), device=dev) - torch.searchsorted(cle_t, cle_t)
    garde = rang < k
    pos = cle_t[garde] * k + rang[garde]
    meil_s.fill_(float('-inf'))
    meil_i.fill_(-1)
    meil_s.view(-1)[pos] = tv[o][garde]
    meil_i.view(-1)[pos] = ti[o][garde]


class Zone:
    """Un sous-ensemble d'une couche (la zone du centre) présenté comme une couche : codes rassemblés, lignes d'origine."""

    def __init__(self, nom, lignes, codes):
        self.nom, self.lignes, self.n = nom, lignes, len(lignes)
        self.mm, self.gpu, self.res_n, self.hote = {'code': codes}, {}, {}, {}


class Couche:
    """Une couche codée, lue en fichiers mappés ; « gpu » et « hote » tiennent ce que la politique installe à demeure."""

    def __init__(self, nom, red):
        self.nom, self.dossier = nom, os.path.join(MOTEUR, nom)
        self.index = json.load(open(os.path.join(self.dossier, 'index.json'), encoding='utf-8'))
        faits, self.n = set(self.index['faits']), 0
        for f in self.index['fichiers']:                        # lignes valides : fichiers faits en tête
            if f['k'] not in faits:
                break
            self.n = f['debut'] + f['lignes']
        self.complet = self.n == self.index['n']
        self.mm = {c: np.load(os.path.join(self.dossier, c + '.npy'), mmap_mode='r') for c in list(COLONNES) + ['code']}
        if self.mm['code'].shape[1] != red.D:
            raise SystemExit('couche %s codée en D = %d, réduction en D = %d : relancer « codes »' % (nom, self.mm['code'].shape[1], red.D))
        # Réduction refaite (« base ») sans refaire les codes : les axes ne correspondent plus. Contrôle par l'empreinte du
        # contenu, écrite par « codes » depuis le 21/12/2026 ; les couches plus anciennes n'en ont pas (la date seule ne
        # suffit pas : une copie identique de reduction.npz change sa date, c'est le cas de moteur_essai).
        e = self.index.get('reduction_empreinte')
        if e and e != getattr(red, 'empreinte', e):
            raise SystemExit('couche %s codée avec une autre réduction que reduction.npz : relancer « codes »' % nom)
        self.debuts = np.array([f['debut'] for f in self.index['fichiers']], dtype=np.int64)
        self.gpu, self.res_n, self.hote = {}, {}, {}             # colonne -> tenseur ; lignes en tête à demeure ; (début, tenseur épinglé)
        self.titres = None
        if nom == 'sujets' and os.path.exists(os.path.join(self.dossier, 'titres.json')):
            self.titres = json.load(open(os.path.join(self.dossier, 'titres.json'), encoding='utf-8'))
        self.perimes = []                                       # fichiers d'origine modifiés depuis le passage
        for f in self.index['fichiers']:
            chemin = os.path.join(PLACES, f['nom'])
            if not os.path.exists(chemin) or os.path.getsize(chemin) != f['octets']:
                self.perimes.append(f['nom'])

    def source_refaite(self):
        """Vrai si moissons.parquet a été réécrit depuis « codes ». Une moisson y est lue par son numéro de ligne : elle porterait le
        titre d'une autre."""
        s = self.index.get('source')
        return bool(s) and marque(F_MOISSONS) not in (None, s)

    def disque(self):
        return sum(os.path.getsize(os.path.join(self.dossier, c + '.npy')) for c in self.mm)


class Moteur:
    def __init__(self, service=False, processeur=False, budget_go=None, racine=None):
        import torch
        self.torch = torch
        torch.backends.cuda.matmul.allow_fp16_reduced_precision_reduction = False   # sommes en précision pleine
        self.edition = portable.Sens(EDITION, racine) if EDITION else None     # d'abord : elle pose les petits fichiers lus juste après
        self.red = Reduction()
        if not os.path.exists(F_THEMES):
            ecrire_themes()
        self.themes = json.load(open(F_THEMES, encoding='utf-8'))['noms']
        self.couches = self.edition.couches() if self.edition else {}
        for nom in COUCHES if not self.edition else ():
            if os.path.exists(os.path.join(MOTEUR, nom, 'index.json')):
                c = Couche(nom, self.red)
                if c.source_refaite():
                    note('couche %s écartée : moissons.parquet a été refait depuis ses codes ; relancer « carte.py moissons » puis '
                         '« moteur.py codes --couche moissons »' % nom)
                elif c.n:
                    self.couches[nom] = c
        self.cuda = torch.cuda.is_available() and not processeur
        self.dev = 'cuda' if self.cuda else 'cpu'
        self.service = service
        self.verrou = threading.Lock()
        self._grand = self._placeur = None
        self._eleve = self._adapt = None                        # élève et adaptateur de requête : chargés au premier besoin
        self._mots = None                                       # connaissance des mots (liens.Mots) : False si absente
        self._index_mots = None                                 # recherche par les mots (liens.IndexMots) : False si absente
        self._meta, self._zones, self._ans, self._zones_tailles = {}, {}, {}, {}
        import collections
        self._textes, self.verrou_modele = collections.OrderedDict(), threading.Lock()   # vecteurs des textes déjà lus
        self._richesse_appels, self._ec_parts, self._ecartes_dernier = [], [], None      # filtre de richesse : écartés
        self._recherche_appels, self._eligibles_dernier = [], None                       # voie de chaque recherche oa
        self.index, self.index_raison = None, 'couche oa absente'
        if self.edition:
            self._mots, self._ans['oa'], self._index_mots = self.edition.comptes_des_mots(), self.edition.ans(), None
            self._index_mots = self.edition.index_mots(self._mots)
            self.index, self.index_raison = self.edition.index(self), ''
        elif 'oa' in self.couches:
            import liens
            ok, self.index_raison = liens.pret()
            if ok:
                self.index = liens.Index(self)
        self.pol = self.decider(service, processeur, budget_go)
        if self.cuda:
            self.copie = torch.cuda.Stream()
            self.ev_copie = [torch.cuda.Event(), torch.cuda.Event()]
            self.ev_calcul = [torch.cuda.Event(), torch.cuda.Event()]
            self.tampons_gpu, self.tampons_hote = {}, {}

    # ------------------------------------------------ politique mémoire
    def decider(self, service, processeur, budget_go):
        torch, D = self.torch, self.red.D
        pol = {'appareil': self.dev, 'service': service}
        if not self.cuda:
            self.B = 1 << 20
            pol.update({'raison': 'demandé (--processeur)' if processeur else 'pas de carte graphique', 'modele': 'cpu',
                        'bloc_lignes': self.B, 'ram': {'libre_go': go(ram_libre()), 'codes': 'fichiers mappés'}})
            return pol
        libre, libre_t, libre_s, total = memoire_gpu(torch)
        budget = budget_go * 1e9 if budget_go else libre / 2
        reste = budget
        modele_gpu = libre >= 4e9 and reste >= 2e9
        if modele_gpu:
            reste -= 1.3e9                                      # grand modèle en demi-précision et sa place de calcul
        par_ligne = 4 * D + 12 * LOT_REQUETES + 32              # tampons, conversion, scores et masques d'un bloc
        travail = min(1.2e9, max(reste * 0.4, 64e6))
        self.B = int(min(1 << 22, 2 ** math.floor(math.log2(max(travail / par_ligne, 65536)))))
        reste -= self.B * par_ligne
        pol.update({'gpu_total_go': go(total), 'gpu_libre_go': go(libre), 'gpu_libre_torch_go': go(libre_t),
                    'gpu_libre_nvidia_smi_go': go(libre_s) if libre_s is not None else None, 'budget_go': go(budget),
                    'modele': 'cuda' if modele_gpu else 'cpu', 'bloc_lignes': self.B, 'travail_go': go(self.B * par_ligne)})
        demeure = {}
        if service:                                             # avec l'index, oa est lu par groupes : rien à demeure
            ordre = [c for c in ('sujets', 'moissons', 'oa') if c in self.couches and not (c == 'oa' and self.index)]
            for nom in ordre:                                   # 1. colonnes des filtres
                c = self.couches[nom]
                cout = c.n * sum(largeur(f, D) for f in FILTRES)
                place = cout <= reste
                if place:
                    for f in FILTRES:
                        c.gpu[f] = self.vers_gpu(c.mm[f], c.n)
                        c.res_n[f] = c.n
                    reste -= cout
                demeure[nom] = {'filtres': place, 'filtres_go': go(cout)}
            for nom in ordre:                                   # 2. codes, autant de lignes que possible
                c = self.couches[nom]
                lignes = int(min(c.n, max(reste, 0) // D))
                if lignes:
                    c.gpu['code'] = self.vers_gpu(c.mm['code'], lignes)
                    c.res_n['code'] = lignes
                    reste -= lignes * D
                demeure[nom]['codes_lignes'] = lignes
                demeure[nom]['codes_part'] = round(lignes / c.n, 4)
            ram = ram_libre() - 6e9                             # 3. RAM épinglée pour ce qui passe par blocs
            epingle = {}
            for nom in ordre:
                c = self.couches[nom]
                for col in ['code'] + FILTRES:
                    debut = c.res_n.get(col, 0)
                    taille = (c.n - debut) * largeur(col, D)
                    if 0 < taille <= ram:
                        try:
                            c.hote[col] = (debut, self.epingler(c.mm[col], debut, c.n))
                            ram -= taille
                            epingle['%s.%s' % (nom, col)] = go(taille)
                        except RuntimeError as e:
                            note('épinglage refusé (%s) : lecture des fichiers mappés' % e)
                            ram = -1
            pol['a_demeure'] = demeure
            if self.index:
                g = self.index.graphe
                pol['index'] = 'oa lu par groupes (liens/) ; graphe %.2f Go %s' % (
                    (g.octets if g else 0) / 1e9, 'absent' if g is None else ('en RAM' if g.en_ram else 'en fichier mappé'))
            pol['ram'] = {'libre_go': go(ram_libre()), 'epinglee_go': epingle,
                          'reste': 'fichiers mappés, copiés par blocs dans des tampons épinglés'}
            pol['budget_reste_go'] = go(reste)
        else:
            pol['a_demeure'] = 'rien (ligne de commande : une seule requête)'
            pol['ram'] = {'libre_go': go(ram_libre()), 'codes': 'fichiers mappés, copiés par blocs dans des tampons épinglés'}
        return pol

    def vers_gpu(self, mm, n, lot=1 << 24):
        torch = self.torch
        premier = vue_signee(mm[:1])
        sortie = torch.empty((n,) + mm.shape[1:], dtype=torch.from_numpy(premier).dtype, device='cuda')
        for a in range(0, n, lot):
            sortie[a:min(n, a + lot)] = torch.from_numpy(vue_signee(np.array(mm[a:min(n, a + lot)]))).cuda()
        return sortie

    def epingler(self, mm, debut, fin, lot=1 << 24):
        torch = self.torch
        t = torch.from_numpy(vue_signee(np.array(mm[debut:debut + 1])))
        sortie = torch.empty((fin - debut,) + tuple(t.shape[1:]), dtype=t.dtype, pin_memory=True)
        vue = sortie.numpy()
        for a in range(debut, fin, lot):
            vue[a - debut:min(fin, a + lot) - debut] = vue_signee(mm[a:min(fin, a + lot)])
        return sortie

    def tampon(self, nom, t, forme, dtype, hote):
        d = self.tampons_hote if hote else self.tampons_gpu
        cle = (nom, t)
        if cle not in d or d[cle].shape[0] < forme[0]:
            d[cle] = self.torch.empty(forme, dtype=dtype, pin_memory=True) if hote else self.torch.empty(forme, dtype=dtype, device='cuda')
        return d[cle]

    def blocs(self, c, noms, n=None, B=None):
        """Parcourt les lignes de la couche par blocs ; rend (début, fin, {colonne: tenseur sur l'appareil}).
        Ce qui n'est pas à demeure est copié dans deux jeux de tampons alternés : bloc suivant pendant le calcul."""
        torch = self.torch
        n = c.n if n is None else n
        B = B or self.B
        if hasattr(c, 'tout_lire'):                             # édition portable : refusé si tout n'est pas sur le disque
            c.tout_lire(noms)
        if not self.cuda:
            for a in range(0, n, B):
                b = min(n, a + B)
                yield a, b, {nom: torch.from_numpy(vue_signee(np.array(c.mm[nom][a:b]))) for nom in noms}
            return
        coupes = sorted(set(range(0, n, B)) | {c.res_n[x] for x in noms if 0 < c.res_n.get(x, 0) < n})
        tranches = list(zip(coupes, coupes[1:] + [n]))

        def preparer(j):
            a, b = tranches[j]
            t = j % 2
            sortie = {nom: c.gpu[nom][a:b] for nom in noms if b <= c.res_n.get(nom, 0)}
            a_copier = [nom for nom in noms if nom not in sortie]
            if not a_copier:
                return sortie
            self.ev_copie[t].synchronize()                     # les tampons hôtes de ce jeu sont libres
            with torch.cuda.stream(self.copie):
                self.copie.wait_event(self.ev_calcul[t])       # le calcul qui lisait ce jeu est fini
                for nom in a_copier:
                    m = c.mm[nom]
                    if nom in c.hote:
                        h = c.hote[nom][1][a - c.hote[nom][0]:b - c.hote[nom][0]]
                    else:
                        modele = torch.from_numpy(vue_signee(np.array(m[:1])))
                        h = self.tampon(nom, t, (B,) + tuple(modele.shape[1:]), modele.dtype, True)[:b - a]
                        h.numpy()[:] = vue_signee(m[a:b])
                    g = self.tampon(nom, t, (B,) + tuple(h.shape[1:]), h.dtype, False)[:b - a]
                    g.copy_(h, non_blocking=True)
                    sortie[nom] = g
                self.ev_copie[t].record(self.copie)
            return sortie

        suivant = preparer(0) if tranches else None
        for j, (a, b) in enumerate(tranches):
            courant = suivant
            torch.cuda.current_stream().wait_event(self.ev_copie[j % 2])
            suivant = preparer(j + 1) if j + 1 < len(tranches) else None
            yield a, b, courant
            self.ev_calcul[j % 2].record()

    # ------------------------------------------------ lecture des textes
    def placeur(self):
        if self._placeur is None:
            self._placeur = Placeur(self.torch, self.dev)
        return self._placeur

    def grand(self):
        if self._grand is None:
            ou, libre = self.pol.get('modele', 'cpu'), ram_libre()
            if ou == 'cpu' and libre < MEMOIRE_MODELE and (os.environ.get('COSMOS_MODELE_QUAND_MEME') != '1' or portable.chez_un_agent()):      # dit avant de charger : la machine se figerait
                raise ValueError('lire un texte charge un modèle de langue qui prend %.1f Go de mémoire ; il en reste %.1f. Fermer des programmes, ou partir d\'une publication (W…). '
                                 'Le charger quand même peut figer la machine : à la personne d\'en décider (cosmos/PORTABLE.md, « Ce qu\'il faut »).' % (MEMOIRE_MODELE / 1e9, libre / 1e9))
            self._grand = charger_grand(ou)
        return self._grand

    def eleve(self):
        """L'élève (celui qui a fait les codes oa), son découpeur et la table thème de la carte -> thème de l'élève. Sur le
        processeur, poids mappés : une requête ne touche que quelques mots, et la carte graphique garde son gigaoctet."""
        if self._eleve is None:
            from transformers import AutoTokenizer
            el = self.edition.eleve(Eleve) if self.edition else Eleve('cpu', mappe=True)
            ids = json.load(open(F_THEMES, encoding='utf-8'))['ids']
            vers = np.array([el.rang.get(t, 0) if t else 0 for t in ids], np.int64)
            self._eleve = (el, AutoTokenizer.from_pretrained(portable.modele_ici(REGLAGES['modele'])), vers)
        return self._eleve

    def adaptateur(self):
        """(W, None) si l'adaptateur de requête est là et fait pour cette réduction, cet élève et cette carte ; sinon
        (None, raison). Voir adaptateur_cmd."""
        if self._adapt is None:
            if not os.path.exists(F_ADAPT):
                self._adapt = (None, 'pas d\'adaptateur : lancer « moteur.py adaptateur »')
            else:
                with np.load(F_ADAPT) as z:
                    attendu = {'reduction': self.red.empreinte, 'eleve': date_fichier(F_ELEVE_PT), 'carte': date_fichier(F_CARTE)}
                    faux = [x for x, v in attendu.items() if str(z[x]) != v]
                    self._adapt = ((self.torch.from_numpy(z['W']).to(self.dev), None) if not faux else
                                   (None, 'adaptateur fait pour un autre %s : relancer « moteur.py adaptateur »' % ', '.join(faux)))
        return self._adapt

    def requete_adaptee(self, X, textes):
        """Requêtes (textes et leurs vecteurs X du grand modèle) ramenées vers l'espace des codes oa (méthode : en tête).
        Mesuré le 22/12/2026, rang exact parmi les 312 M codes (_revue/_mesure_adaptateur.py) : une publication cherchée
        par son titre est dans les 100 premières 42 fois sur 100 (20 sans adaptateur), rang médian 282 (2 795) ; par une
        reformulation abstraite, 14 fois sur 100 (9), rang médian 9 632 (16 674)."""
        torch = self.torch
        from eleve import jetons
        W, _ = self.adaptateur()
        el, tok, vers = self.eleve()
        _, _, _, th = self.placeur().placer(X)
        G = el.lire_jetons(jetons(tok, textes), vers[np.asarray(th)]).float().to(self.dev)
        E = torch.cat([X.float(), G, torch.ones((len(X), 1), device=self.dev)], 1)
        return torch.nn.functional.normalize(E @ W, dim=-1)

    def lire_requetes(self, textes, forme=None):
        """LA lecture d'une requête, la même pour chercher, mesurer, ponts, chemin et le langage : textes -> requêtes
        réduites, (m, D) si la même vaut pour toutes les couches (forme « grand », ou pas d'adaptateur valable), sinon
        (m, 2, D), une version par sorte de couche (pour_couche). Forme par défaut : adaptée."""
        if self.edition:
            return self.edition.vecteurs(self.forme_requete(forme)['forme'], textes, lambda: self._requetes(textes, forme))
        return self._requetes(textes, forme)

    def places_de(self, textes):
        """La place de chaque texte sur la carte : (distance, direction, constellation, trois thèmes). Elle vient du modèle de langue et de la boussole : sur
        une édition, la preuve la déclare."""
        def lire():
            return self.torch.from_numpy(np.column_stack(self.placeur().placer(self.lire_textes(textes))).astype(np.float32))
        x = (self.edition.vecteurs('place', textes, lire) if self.edition else lire()).numpy()
        cat, th = x[:, 4].astype(np.int64), x[:, 5:].astype(np.int64)
        if th.min() < 0 or th.max() >= len(self.themes):
            raise ValueError('place mal formée')
        return x[:, 0], x[:, 1:4], cat, th

    def _requetes(self, textes, forme):
        X = self.lire_textes(textes)
        Z = self.red.reduire(self.torch, X).float()
        if self.forme_requete(forme)['forme'] == 'grand':
            return Z
        return self.torch.stack([self.requete_adaptee(X, textes), Z], 1)

    def mots(self):
        """Ce que le corpus sait des mots (liens.Mots, comptes de l'étape richesse), lu une fois ; None s'ils n'y sont pas."""
        if self._mots is None:
            import liens
            self._mots = liens.Mots() if self.richesse_lisible() and os.path.exists(liens.fichier('richesse_comptes')) else False
        return self._mots or None

    def mots_douteux(self, textes):
        """{texte: avertissement} pour les textes dont le corpus connaît trop peu les mots (liens.Mots) : leurs voisins ne
        veulent rien dire, même à 0,90. Vide si la richesse des titres n'est pas calculée."""
        mots, r = self.mots(), {}
        for x in dict.fromkeys(textes) if mots else ():
            j = mots.juger(x)
            if j and j['douteux']:
                r[x] = ('texte douteux : %d mots porteurs de sens, %d %% de mots connus du corpus ; un score haut peut n\'y rien vouloir dire'
                        % (j['porteurs'], round(100 * j['connus'])))
        return r

    def forme_requete(self, forme=None):
        """La forme que prend une requête pour oa : {'forme': adaptee | grand, 'raison' si ce n'est pas la forme voulue}."""
        if (forme or FORMES_REQUETE[0]) == 'grand':
            return {'forme': 'grand'}
        W, raison = self.adaptateur()
        return {'forme': 'adaptee'} if W is not None else {'forme': 'grand', 'raison': raison}

    def lire_textes(self, textes):
        """Textes -> vecteurs recentrés de norme 1 (m, 1024), sur l'appareil de recherche. Les vecteurs déjà lus sont
        gardés (4 096 textes au plus) : le service lit d'avance, en un seul lot, les textes des requêtes qui attendent."""
        torch = self.torch
        with self.verrou_modele:
            manquent = list(dict.fromkeys(x for x in textes if x not in self._textes))
            if manquent:
                E = self.grand().plonger(manquent, lot=32, longueur=512, bavard=False)
                X = torch.nn.functional.normalize(torch.from_numpy(E.astype(np.float32)).to(self.dev) - self.placeur().mu, dim=-1)
                for x, v in zip(manquent, X):
                    self._textes[x] = v
            if not textes:
                return None
            sortie = torch.stack([self._textes[x] for x in textes])
            while len(self._textes) > 4096:
                self._textes.popitem(last=False)
            return sortie

    def prelire(self, textes):
        """Service : lit d'avance les textes d'une requête, hors du verrou des recherches, en lot avec ceux des requêtes
        arrivées au même moment (attente de 3 ms au plus pour les rassembler)."""
        import queue
        if not textes:
            return
        if not hasattr(self, '_file'):
            self._file = queue.Queue()

            def travailleur():
                while True:
                    lot = [self._file.get()]
                    fin = time.time() + 0.003
                    while time.time() < fin:
                        try:
                            lot.append(self._file.get(timeout=max(0.0, fin - time.time())))
                        except queue.Empty:
                            break
                    try:
                        self.lire_textes([x for t, _ in lot for x in t])
                    except Exception as e:                      # la requête relira elle-même et rendra l'erreur
                        note('lecture groupée :', repr(e))
                    for _, ev in lot:
                        ev.set()
            threading.Thread(target=travailleur, daemon=True).start()
        ev = threading.Event()
        self._file.put((list(textes), ev))
        ev.wait(120)

    # ------------------------------------------------ masques des filtres
    def colonnes_filtre(self, f):
        noms = set()
        if f.get('d_min') is not None or f.get('d_max') is not None:
            noms.add('d')
        if f.get('cat'):
            noms.add('cat')
        if f.get('annee_min') is not None or f.get('annee_max') is not None:
            noms.add('an')
        if f.get('cites_min'):
            noms.add('cites')
        if f.get('richesse_min'):
            noms.add('richesse')
            if RICHESSE_GARDE_CITES:
                noms.add('cites')
        return noms

    def masque(self, col, f):
        torch = self.torch
        ok = None

        def et(x):
            nonlocal ok
            ok = x if ok is None else ok & x
        if f.get('d_min') is not None:
            et((col['d'].int() & 0xFFFF) >= int(math.ceil(f['d_min'] * 65535)))
        if f.get('d_max') is not None:
            et((col['d'].int() & 0xFFFF) <= int(math.floor(f['d_max'] * 65535)))
        if f.get('cat'):
            table = torch.zeros(256, dtype=torch.bool, device=col['cat'].device)
            table[[CLES.index(x) for x in f['cat']]] = True
            et(table[col['cat'].long()])
        if f.get('annee_min') is not None:
            et(col['an'].int() >= max(1, f['annee_min'] - 1870))
        if f.get('annee_max') is not None:
            an = col['an'].int()
            et((an <= f['annee_max'] - 1870) & (an > 0))
        if f.get('cites_min'):
            et(col['cites'].int() >= int(octet_cites(f['cites_min'])))
        if f.get('richesse_min') and 'richesse' in col:
            et(~pauvres(torch, col['richesse'].int(), col['cites'].int() if 'cites' in col else None,
                        int(math.ceil(2 * f['richesse_min'] - 1e-9))))
        return ok

    # ------------------------------------------------ recherche
    def requetes(self, Z):
        """Requêtes réduites (m, D), prêtes pour « produits » : (m, 2, D). Chacune, arrondie à 2^23 pas au plus (la finesse d'un float32), est la somme
        de deux moitiés de 2 048 multiples au plus."""
        torch = self.torch
        Q = self.red.requete(torch, Z.to(self.dev).float()).double()
        _, e = torch.frexp(Q.abs().amax(-1, keepdim=True))       # |Q| < 2^e
        pas = torch.ldexp(torch.ones_like(Q[..., :1]), e - 23)
        q = torch.round(Q / pas)
        gros = torch.round(q / 4096)
        return torch.stack([gros * 4096 * pas, (q - gros * 4096) * pas], 1).float()

    @staticmethod
    def produits(Q, code):
        """Scores (m, B) de B codes bruts. Chaque moitié de requête donne des sommes de 48 entiers de moins de 2^24 au total : exactes en float32,
        dans n'importe quel ordre d'addition ; reste une seule addition, que toute machine arrondit pareil. AVEC LE MÊME VECTEUR, le score, les égalités et
        la liste sont donc les mêmes sur processeur et sur carte graphique, sous Windows et sous Linux, quels que soient la taille des blocs et l'ordre des
        lignes. En partant d'un texte, non : le modèle de langue en tire des nombres un peu différents d'une machine à l'autre (charger_grand : demi-précision
        sur la carte graphique). Une preuve porte donc le vecteur."""
        code = code.float()
        return (Q[:, 0] @ code.T).add_(Q[:, 1] @ code.T)

    def bloc_pour(self, m):
        """Taille de bloc pour m requêtes : la place de travail est comptée pour LOT_REQUETES ; au-delà, blocs plus petits
        (un seul parcours des codes pour tout le lot)."""
        if m <= LOT_REQUETES:
            return self.B
        return int(max(1 << 15, 2 ** math.floor(math.log2(max(1.0, self.B * LOT_REQUETES / m)))))

    def balayer(self, c, Q, k, par_cat, f, compter=None, aussi=None, eligibles=False):
        """Comme _balayer, et à score égal le plus petit numéro (W, S ou M) passe devant : la réponse ne dépend ni de l'ordre des fichiers ni
        de la taille des blocs. On demande quelques points de plus que k ; tant qu'ils ont tous le score du k-ième, on en demande davantage."""
        kk, tout = k, k + k // 4 + 16
        while True:
            kk = min(tout, max(c.n, k))
            s, i, nb = self._balayer(c, Q, kk, par_cat, f, compter, aussi, eligibles, k)
            if kk < tout or not ((i[:, :, -1] >= 0) & (s[:, :, -1] == s[:, :, k - 1])).any():      # tout est lu, ou plus aucune égalité coupée
                break
            tout *= 8
        L = i if getattr(c, 'lignes', None) is None or not c.n else np.where(i >= 0, np.asarray(c.lignes[np.maximum(i, 0)]).astype(np.int64), -1)
        o = np.lexsort((self.numeros(c.nom, L), -s), axis=-1)[:, :, :k]
        return np.take_along_axis(s, o, 2), np.take_along_axis(i, o, 2), nb

    def numeros(self, nom, lignes):
        """Numéro W des lignes de oa ; dans les autres couches, le numéro est la ligne. (-1 reste -1.)"""
        if nom != 'oa':
            return lignes
        return np.where(lignes >= 0, np.asarray(self.couches['oa'].mm['id'][np.maximum(lignes, 0)]).astype(np.int64), -1)

    def _balayer(self, c, Q, k, par_cat, f, compter, aussi, eligibles, k_temoin):
        """Une couche (ou une zone) : meilleurs k par requête (et par constellation si par_cat). compter : seuil de score,
        rend aussi le nombre de points au-dessus. aussi : une requête (1, D) de plus ; le score d'un point devient la plus
        faible de ses deux ressemblances (les points « entre » chaque requête et celle-là).
        eligibles : garde dans self._eligibles_dernier le masque (numpy, un booléen par point) des points qui passent tous
        les filtres, ou None s'il n'y a aucun filtre (par_index s'en sert pour savoir si la sonde a lu assez de points).
        Rend (scores (m, G, k), lignes (m, G, k), nombres ou None) en numpy."""
        torch = self.torch
        m, G = Q.shape[0], (8 if par_cat else 1)
        noms = ['code'] + sorted(x for x in self.colonnes_filtre(f) | ({'cat'} if par_cat else set()) if x in c.mm)
        meil_s = torch.full((m, G, k), float('-inf'), device=self.dev)
        meil_i = torch.full((m, G, k), -1, dtype=torch.long, device=self.dev)
        nb = torch.zeros(m, dtype=torch.long, device=self.dev) if compter is not None else None
        bornes = f.get('_bornes_centre')
        if bornes is not None:
            Qc = self.requetes(torch.as_tensor(f['_centre'], dtype=torch.float32, device=self.dev)[None, :])
        # Filtre de richesse : un témoin garde aussi les k meilleurs sans ce filtre, pour dire combien il en a écartés.
        rmin = f.get('richesse_min') if 'richesse' in c.mm else None
        seuil_r = int(math.ceil(2 * rmin - 1e-9)) if rmin else None
        f_base = {x: v for x, v in f.items() if x != 'richesse_min'} if rmin else f
        if rmin:
            tem_s, tem_i = torch.full_like(meil_s, float('-inf')), torch.full_like(meil_i, -1)
        elig = [] if eligibles else None
        for a, b, col in self.blocs(c, noms, B=self.bloc_pour(m)):
            code = col['code'].float()
            S = self.produits(Q, code)
            if aussi is not None:
                torch.minimum(S, self.produits(aussi, code), out=S)
            ok = self.masque(col, f_base)
            if bornes is not None:                              # distance à un autre centre : bornes de ressemblance
                sc = self.produits(Qc, code)[0]
                for x, garde in ((bornes[0], lambda v, x: v >= x), (bornes[1], lambda v, x: v <= x)):
                    if x is not None:
                        ok = garde(sc, x) if ok is None else ok & garde(sc, x)
            del code
            if ok is not None:
                S.masked_fill_(~ok[None, :], float('-inf'))
            if rmin:
                fusionner(torch, tem_s, tem_i, S, a, col['cat'].long() if par_cat else None, k)
                pauvre = pauvres(torch, col['richesse'].int(), col['cites'].int() if 'cites' in col else None, seuil_r)
                S.masked_fill_(pauvre[None, :], float('-inf'))
                if elig is not None:
                    ok = ~pauvre if ok is None else ok & ~pauvre
            if elig is not None and ok is not None:
                elig.append((a, ok.cpu().numpy()))
            if nb is not None:
                nb += (S > compter).sum(1)
            fusionner(torch, meil_s, meil_i, S, a, col['cat'].long() if par_cat else None, k)
        self._ecartes_dernier = None
        if elig is not None:
            self._eligibles_dernier = None
            if elig:                                            # un filtre : masque complet (blocs sans filtre = tout éligible)
                tout = np.ones(c.n, bool)
                for a, x in elig:
                    tout[a:a + len(x)] = x
                self._eligibles_dernier = tout
        if rmin and not c.n:                                     # aucune publication assez citée dans les groupes lus
            self._ecartes_dernier = np.zeros(len(tem_i), np.int64)
        elif rmin:
            ti = tem_i.cpu().numpy()[:, :, :k_temoin]            # les écartés se comptent sur les k points demandés
            ri = np.asarray(c.mm['richesse'][np.maximum(ti, 0).ravel()]).reshape(ti.shape)
            ci = np.asarray(c.mm['cites'][np.maximum(ti, 0).ravel()]).reshape(ti.shape) if 'cites' in c.mm else None
            self._ecartes_dernier = ((ti >= 0) & pauvres(np, ri, ci, seuil_r)).sum(axis=(1, 2))
        return meil_s.cpu().numpy(), meil_i.cpu().numpy(), (nb.cpu().numpy() if nb is not None else None)

    def chercher_codes(self, Z, couches, k, par_cat, f, aussi=None):
        """Z : (m, D) ou (m, 2, D) requêtes réduites (pour_couche). Rend, pour chaque requête et chaque groupe, la liste
        (score, couche, ligne). aussi : (1, D) ou (1, 2, D), voir balayer. Le filtre sur les citations ne vaut que pour oa (les autres couches n'en ont pas).
        cites_min est exact : l'octet des citations est approché (79 = 96 à 106 citations) ; quand il ne sépare pas
        cites_min de cites_min − 1, on cherche plus de k points, on retire ceux qui ont moins de cites_min citations
        exactes (fiches), et on recommence plus large tant qu'une liste pleine en a perdu (relecture du 21/12/2026 :
        avant, 86 résultats rendus pour k = 100 alors qu'il en restait)."""
        cm = f.get('cites_min')
        if not cm or 'oa' not in couches or int(octet_cites(cm)) != int(octet_cites(cm - 1)):
            return self._chercher_codes(Z, couches, k, par_cat, f, aussi)
        kk = k
        while True:
            kk = int(kk * 1.3) + 10
            n_r, n_c = len(self._richesse_appels), len(self._recherche_appels)
            res = self._chercher_codes(Z, couches, kk, par_cat, f, aussi)
            oa = {l for groupes in res for liste in groupes for _, nom, l in liste if nom == 'oa'}
            fi = self.fiches({('oa', l) for l in oa})
            bas = {l for l in oa if (fi[('oa', l)]['citations'] or 0) < cm}
            propres = [[[x for x in liste if not (x[1] == 'oa' and x[2] in bas)] for liste in groupes] for groupes in res]
            court = any(len(p) < k and len(liste) >= kk for ga, gb in zip(res, propres) for liste, p in zip(ga, gb))
            if not court or kk > 8 * k + 200:                  # chaque liste a k points, ou il n'y en a pas plus
                return [[p[:k] for p in groupes] for groupes in propres]
            del self._richesse_appels[n_r:], self._recherche_appels[n_c:]   # recherche refaite plus large : compter une fois

    def _chercher_codes(self, Z, couches, k, par_cat, f, aussi=None):
        torch = self.torch
        m, G = Z.shape[0], (8 if par_cat else 1)
        f = self.filtre_centre(f)
        sans_cites = {x: v for x, v in f.items() if x not in ('cites_min', 'richesse_min')}
        if not self.richesse_lisible():                         # richesse : oa par l'index seulement
            f = {x: v for x, v in f.items() if x != 'richesse_min'}
        tous = [[[] for _ in range(G)] for _ in range(m)]
        with torch.inference_mode():
            for nom in couches:
                c = self.couches[nom]
                self._ec_parts = []
                Zc, Ac = pour_couche(Z, nom), None if aussi is None else pour_couche(aussi, nom)
                Q, A = self.requetes(Zc), None if aussi is None else self.requetes(Ac)
                if nom == 'oa' and self.index is not None and not f.get('exact'):
                    s, i = self.par_index(Zc, Q, A, Ac, k, par_cat, f)
                elif nom == 'oa' and self.index is not None:
                    s, i = self.balayer_rangee(Q, k, par_cat, f, A)
                else:
                    s, i, _ = self.balayer(c, Q, k, par_cat, f if nom == 'oa' else sans_cites, aussi=A)
                if nom == 'oa' and f.get('richesse_min') and self._ec_parts and all(x is not None for x in self._ec_parts):
                    self._richesse_appels.append([int(x) for x in np.concatenate(self._ec_parts)])
                for q in range(m):
                    for g in range(G):
                        tous[q][g] += [(float(s[q, g, j]), nom, int(i[q, g, j])) for j in range(k) if i[q, g, j] >= 0]
        return [[sorted(l, key=lambda x: -x[0])[:k] for l in groupes] for groupes in tous]                # tri stable : l'ordre de balayer reste

    # ------------------------------------------------ recherche par les mots du titre (liens.IndexMots)
    def index_mots(self):
        """L'index des mots des titres, ouvert une fois ; None tant que l'étape mots n'est pas finie."""
        if self._index_mots is None:
            import liens
            fini = self.index is not None and self.index.fiches is not None and liens.etat_mots(self.index.etat).get('fini')
            self._index_mots = liens.IndexMots(self.mots(), self.index.fiches) if fini and self.mots() is not None else False
        return self._index_mots or None

    def par_mots(self, texte, k, f):
        """Les k publications oa dont le titre partage le plus de mots avec ce texte (BM25), sous les mêmes filtres que
        chercher_codes : [(note, part des mots du texte, ligne)]. Un titre d'un seul mot n'est rendu que si richesse_min est levé."""
        ix, torch, f = self.index_mots(), self.torch, self.filtre_centre(f)
        if ix is None:
            raise ValueError('pas d\'index des mots : lancer « moteur.py liens --etapes mots » (fiches et richesse d\'abord)')
        mm, noms, bornes = self.couches['oa'].mm, self.colonnes_filtre(f), f.get('_bornes_centre')
        SIGNES = {'d': np.int16}

        def garde(L):
            ok = np.ones(len(L), bool)
            if noms:
                col = {x: np.asarray(mm[x][L]) for x in noms if x != 'richesse'}
                if 'richesse' in noms and self.richesse_lisible():
                    col['richesse'] = np.asarray(self.index.richesse_lignes[L])
                masque = self.masque({x: torch.from_numpy(v.view(SIGNES.get(x, v.dtype))) for x, v in col.items()}, f)
                ok = ok if masque is None else masque.numpy()
            if f.get('richesse_min'):
                ok = ok & (ix.nombre[L] >= 2)
            if bornes is not None:
                s = self.ressemblances(L, torch.as_tensor(f['_centre'], dtype=torch.float32)[None])
                ok = ok & (s >= (bornes[0] if bornes[0] is not None else -2)) & (s <= (bornes[1] if bornes[1] is not None else 2))
            return ok
        n = k + (k // 5 + 10 if f.get('cites_min') else 0)
        if self.edition:                                        # d'abord ce qui ne lit presque rien ; le reste, seulement pour les titres en tête
            r = ix.chercher(texte, n, self.edition.dans_la_zone(f.get('d_max')), garde)
        else:
            r = ix.chercher(texte, n, garde)
        if f.get('cites_min'):                                  # l'octet des citations est approché : exact sur les fiches
            fi = self.index.fiches.lire(np.array([x[2] for x in r], np.int64))
            r = [x for x in r if fi[x[2]]['cites'] >= f['cites_min']]
        return r[:k]

    def ressemblances(self, lignes, z):
        """Ressemblance de publications oa (lignes) avec une requête réduite (1, D) ou (1, 2, D), comme chercher_codes la note."""
        torch = self.torch
        with torch.inference_mode():
            q = self.requetes(pour_couche(z, 'oa'))[:1]
            s = [self.produits(q, torch.from_numpy(np.array(self.couches['oa'].mm['code'][lignes[a:a + 65536]])).to(self.dev))[0].cpu()
                 for a in range(0, len(lignes), 65536)]
        return torch.cat(s).numpy() if s else np.zeros(0, np.float32)

    def deux_voies(self, sens, mots, k, z):
        """Une liste de k publications à partir des deux voies, chacune son tour (le sens d'abord), sans doublon.
        sens : [(score, couche, ligne)] ; mots : [(note, part, ligne)]. Rend ([(score, couche, ligne)], {(couche, ligne):
        {'voie', 'part_mots'}}) ; score = ressemblance de sens dans les deux cas, donc la liste n'est pas triée par score."""
        parts = {('oa', l): p for _, p, l in mots}
        scores = {x[1:]: x[0] for x in sens}
        manque = [l for _, l in parts if ('oa', l) not in scores]
        notes = dict(zip(manque, self.ressemblances(np.array(manque, np.int64), z).tolist())) if manque else {}
        a, b = [x[1:] for x in sens], list(parts)
        ordre = dict.fromkeys(x for paire in itertools.zip_longest(a, b) for x in paire if x is not None)
        liste = list(ordre)[:k]
        return ([(scores[x] if x in scores else notes[x[1]], *x) for x in liste],
                {x: {'voie': ('sens et mots' if x in parts else 'sens') if x in scores else 'mots',
                     **({'part_mots': round(parts[x], 3)} if x in parts else {})} for x in liste})

    def dire_voies(self, fiches, voies):
        """Ajoute voie et part_mots aux fiches rendues (fiches : liste ; voies : rendu de deux_voies)."""
        ids = {'%s%d' % (PREFIXE[nom], int(self.couches[nom].mm['id'][l])): v for (nom, l), v in voies.items()}
        return [dict(x, **ids[x['id']]) for x in fiches]

    def richesse_defaut(self, dem):
        """ponts, chemin : richesse_min demandée, sinon RICHESSE_PISTE si la richesse est calculée ; 0 lève le filtre."""
        if dem.get('richesse_min') is not None:
            return dem['richesse_min'] or None
        return RICHESSE_PISTE if self.richesse_lisible() else None

    def richesse_lisible(self):
        """La richesse des titres (liens.etape_richesse) est-elle là ? Sinon le filtre richesse_min est sans effet."""
        return self.index is not None and 'richesse' in self.index.tri

    def richesse_de(self, lignes):
        """Bits d'information du titre de publications oa (lignes d'origine), ou None si la richesse n'est pas calculée."""
        if self.index is None or self.index.richesse_lignes is None:
            return None
        return np.asarray(self.index.richesse_lignes[np.asarray(lignes, dtype=np.int64)]).astype(np.float64) / 2

    POINTS_LOT = 4_000_000                                      # points lus au plus par lot de requêtes (voir par_index)
    PART_BALAYAGE = 0.05                                        # au-delà de cette part des points, balayage complet
    PART_CIBLE = 0.9                                            # part de la cible de points éligibles qui suffit : la sonde vise
    #                                                             la cible sans connaître les filtres, donc un filtre qui n'écarte
    #                                                             que 1 % des points (la richesse) faisait relire 8 fois plus

    def balayer_rangee(self, Q, k, par_cat, f, A, raison='exact demandé'):
        """Balayage complet de oa dans l'ordre rangé de l'index (mêmes fichiers que l'index : un seul jeu de codes en
        cache). Rend (scores, lignes d'origine)."""
        z = self.index.rangee
        s, i, _ = self.balayer(z, Q, k, par_cat, f, aussi=A)
        self._ec_parts.append(self._ecartes_dernier)
        self._recherche_appels.append({'voie': 'balayage complet', 'raison': raison, 'requetes': int(Q.shape[0])})
        return s, np.where(i >= 0, np.asarray(z.lignes[np.maximum(i, 0)]).astype(np.int64), -1)

    ELARGIR = (1, 8, 64)                                        # facteurs de sonde essayés avant le balayage complet

    def manque_eligibles(self, c, ids, par_req, groupes, k, par_cat):
        """Après balayer(…, eligibles=True) sur la zone c (groupes ids) : plus petit rapport, sur les requêtes (et les
        constellations sondées), entre les points éligibles lus dans SES groupes et la cible de la sonde. ≥ 1 : la sonde
        a lu autant de points éligibles que si les effectifs des groupes avaient connu tous les filtres. Rend (rapport,
        plus petit nombre de points éligibles lus)."""
        ok = self._eligibles_dernier
        if ok is None:                                          # aucun filtre hors de ceux que les effectifs connaissent
            return 1.0, None
        ix = self.index
        # points lus par groupe (zone rangée, groupes triés)
        tailles = np.diff(np.concatenate([np.searchsorted(c.pos, ix.debut[ids]), [c.n]]))
        gi = np.repeat(np.arange(len(ids)), tailles)
        if par_cat:
            el = np.bincount(gi[ok] * 8 + np.asarray(c.mm['cat'])[ok].astype(np.int64), minlength=len(ids) * 8).reshape(-1, 8)
        else:
            el = np.bincount(gi[ok], minlength=len(ids))[:, None]
        cible = ix.cible_sonde(k, par_cat)
        rapport, mini = np.inf, None
        for v, par in enumerate(par_req):
            col = groupes[v] if par_cat else 0
            for g in par:
                n = int(el[np.searchsorted(ids, g), col].sum())
                rapport = min(rapport, n / cible)
                mini = n if mini is None else min(mini, n)
        return rapport, mini

    class ToutLire(Exception):
        """Une partie d'un lot coupé demande le balayage complet : il est fait une fois, pour tout le lot."""

    def par_index(self, Z, Q, A, aussi, k, par_cat, f):
        n_e, n_a = len(self._ec_parts), len(self._recherche_appels)
        try:
            return self._par_index(Z, Q, A, aussi, k, par_cat, f)
        except self.ToutLire as e:
            del self._ec_parts[n_e:], self._recherche_appels[n_a:]
            return self.balayer_rangee(Q, k, par_cat, f, A, str(e))

    def _par_index(self, Z, Q, A, aussi, k, par_cat, f, profondeur=0, facteur=1):
        """oa par l'index : seuls les groupes les plus proches de chaque requête sont lus, puis balayés ensemble.
        Choix fait à chaque demande : si l'union des groupes d'un lot dépasse POINTS_LOT points, le lot est coupé en deux
        (sinon chaque requête balaie les points de toutes les autres : mesuré, 32 requêtes « par constellation » ensemble
        50 s contre ~4 s une à une). Rend (scores, lignes d'origine) comme balayer.
        Les effectifs des groupes ne connaissent que les citations (segment qualité) et la constellation : d, années,
        richesse et autre centre ne sont connus qu'à la lecture. Si, pour une requête, les points lus qui passent tous
        les filtres sont moins que PART_CIBLE de la cible de la sonde, la sonde est élargie (ELARGIR), puis on balaie tout,
        une seule fois pour le lot entier (ToutLire) : la réponse a toujours lu à peu près autant de points éligibles que
        sans filtre (relecture du 21/12/2026 : avant, 3 résultats
        sur 50 à d ≥ 0,7 depuis un point proche du centre)."""
        torch, ix = self.torch, self.index
        qualite = bool(f.get('cites_min')) and int(octet_cites(f['cites_min'])) >= ix.seuil_q
        cats = [CLES.index(x) for x in f['cat']] if f.get('cat') else None
        groupes = (cats or list(range(8))) if par_cat else None
        Zn = normer(Z.to(self.dev))
        An = None if aussi is None else normer(aussi.to(self.dev))
        m = Z.shape[0]
        while True:
            ids, par_req = ix.sonder(Zn, k, groupes, qualite, An, cats, facteur, detail=True)
            points = int((ix.nq[ids] if qualite else ix.tailles[ids]).sum())
            total = points                                      # points que l'index lirait en tout, lots coupés compris
            if not profondeur and m > 1 and points > self.POINTS_LOT:
                total = sum(int((ix.nq[x] if qualite else ix.tailles[x]).sum())
                            for x in (ix.sonder(Zn[j:j + 1], k, groupes, qualite, An, cats, facteur) for j in range(m)))
            if total > ix.etat['n'] * self.PART_BALAYAGE:
                # plus de PART_BALAYAGE des points à lire par morceaux : le balayage complet (lecture suivie, rappel 1)
                # coûte moins (mesuré : 32 requêtes « par constellation », index 15,7 à 27,7 s, balayage 3,8 à 5,2 s)
                self._sondes = ('balayage complet', total)
                raise self.ToutLire('moins cher que l\'index' if facteur == 1 else
                                    'filtres étroits : trop peu de points éligibles dans les groupes proches')
            if m > 1 and points > self.POINTS_LOT:
                h = m // 2
                s1, i1 = self._par_index(Z[:h], Q[:h], A, aussi, k, par_cat, f, profondeur + 1, facteur)
                s2, i2 = self._par_index(Z[h:], Q[h:], A, aussi, k, par_cat, f, profondeur + 1, facteur)
                return np.concatenate([s1, s2]), np.concatenate([i1, i2])
            c = ix.rassembler(ids, qualite)
            self._sondes = (len(ids), c.n)
            s, i, _ = self.balayer(c, Q, k, par_cat, f, aussi=A, eligibles=True)
            rapport, mini = self.manque_eligibles(c, ids, par_req, groupes, k, par_cat)
            if rapport >= self.PART_CIBLE or len(ids) >= int((ix.tailles > 0).sum()):          # assez lu, ou tout lu
                self._ec_parts.append(self._ecartes_dernier)
                self._recherche_appels.append({'voie': 'index', 'requetes': m, 'groupes_lus': int(len(ids)), 'points_lus': int(c.n),
                                               'eligibles_lus_min': mini, 'sonde_elargie': facteur})
                if not c.n:                                     # aucun groupe (constellation vide) : rien à rendre
                    return s, np.full(i.shape, -1, np.int64)
                return s, np.where(i >= 0, c.lignes[np.maximum(i, 0)], -1)
            suivants = [x for x in self.ELARGIR if x > facteur]
            if not suivants:
                raise self.ToutLire('filtres étroits : trop peu de points éligibles dans les groupes proches')
            facteur = suivants[0]

    def filtre_centre(self, f):
        """Avec un autre centre (f['_centre'] = vecteur réduit), d_min / d_max portent sur la distance à ce centre :
        bornes de ressemblance (étalon de liens.Index) appliquées dans balayer."""
        centre = f['_centre'] if f.get('_centre') is not None else getattr(self, '_centre_req', None)
        if centre is None or (f.get('d_min') is None and f.get('d_max') is None) or self.index is None:
            return f
        g = {x: v for x, v in f.items() if x not in ('d_min', 'd_max')}
        g['_centre'] = centre
        # d_min = 0 et d_max = 1 ne bornent rien : l'étalon s'arrête à la plus forte ressemblance apprise, qui écarterait
        # les points plus proches du centre choisi que tout l'échantillon (relecture du 21/12/2026)
        dmax = f['d_max'] if f.get('d_max') is not None and f['d_max'] < 1 else None
        dmin = f['d_min'] if f.get('d_min') is not None and f['d_min'] > 0 else None
        if dmax is None and dmin is None:
            return g
        g['_bornes_centre'] = (self.index.sim_de_d(dmax) if dmax is not None else None,
                               self.index.sim_de_d(dmin) if dmin is not None else None)
        return g

    # ------------------------------------------------ zone du centre : rassemblée une fois, gardée (service)
    def zone_centre(self, nom, d_centre, centre=None):
        """Les points d'une couche à d ≤ d_centre, codes rassemblés en un bloc (sur la carte graphique si ≤ 1 Go).
        centre : vecteur réduit d'un autre centre (d estimée par l'étalon de liens.Index)."""
        torch = self.torch
        cle = (nom, int(math.floor(d_centre * 65535)), None if centre is None else tuple(np.round(np.asarray(centre), 5).tolist()))
        if cle in self._zones:
            return self._zones[cle]
        c, seuil, L = self.couches[nom], cle[1], 1 << 24
        ix = self.index if nom == 'oa' else None
        if centre is not None:                                  # autre centre : ressemblance au centre ≥ seuil (étalon)
            import liens
            smin = self.index.sim_de_d(d_centre) if self.index else 1 - d_centre
            Qc = self.requetes(torch.as_tensor(np.asarray(centre), dtype=torch.float32, device=self.dev)[None, :])
            if ix is not None:                                  # les centres des groupes trient d'abord les groupes
                ids = ix.groupes_vers(centre, smin - MARGE_ZONE)
                P = liens.plages(ix.debut[ids], ix.tailles[ids])
            else:
                P = np.arange(c.n, dtype=np.int64)
            src = ix.tri['code'] if ix is not None else c.mm['code']
            garde = []
            for a in range(0, len(P), 1 << 22):
                s = self.produits(Qc, torch.from_numpy(np.asarray(src[P[a:a + (1 << 22)]])).to(self.dev))[0]      # comme le balayage d'une grande zone
                garde.append(P[a:a + (1 << 22)][(s >= smin).cpu().numpy()])
            P = np.concatenate(garde) if garde else np.zeros(0, np.int64)
            lignes = np.asarray(ix.ordre[P]).astype(np.int64) if ix is not None else P
            codes = np.asarray(src[P])
        elif ix is not None:                                    # colonnes rangées : lecture de d en suite, codes par plages
            P, codes = ix.zone(seuil)
            lignes = np.asarray(ix.ordre[P]).astype(np.int64)
        else:
            if self.cuda and 'd' in c.gpu:
                lignes = torch.nonzero((c.gpu['d'].int() & 0xFFFF) <= seuil).flatten().cpu().numpy()
            else:
                lignes = np.concatenate([a + np.flatnonzero(np.asarray(c.mm['d'][a:min(c.n, a + L)]) <= seuil) for a in range(0, c.n, L)]
                                        or [np.zeros(0, np.int64)]).astype(np.int64)
            codes = np.empty((len(lignes), self.red.D), dtype=np.int8)
            for a in range(0, len(lignes), 1 << 20):
                codes[a:a + (1 << 20)] = c.mm['code'][lignes[a:a + (1 << 20)]]
        z = Zone(nom, lignes, codes)
        if self.cuda and z.n and codes.nbytes <= 1e9:
            z.gpu['code'], z.res_n['code'] = torch.from_numpy(codes).cuda(), z.n
        if len(self._zones) >= 4:
            self._zones.pop(next(iter(self._zones)))
        self._zones[cle] = z
        return z

    ZONE_MAX = 8_000_000                                        # points au plus d'une zone du centre copiée et gardée (~0,5 Go)

    def taille_zone(self, nom, d_centre, centre=None):
        """Nombre de points de la zone du centre (au plus : pour un autre centre, les groupes candidats), sans rien copier."""
        cle = ('taille', nom, int(math.floor(d_centre * 65535)), None if centre is None else tuple(np.round(np.asarray(centre), 5).tolist()))
        if cle not in self._zones_tailles:
            c, ix, L = self.couches[nom], (self.index if nom == 'oa' else None), 1 << 24
            if centre is not None:
                if ix is None:
                    n = c.n
                else:
                    smin = ix.sim_de_d(d_centre)
                    n = int(ix.tailles[ix.groupes_vers(centre, smin - MARGE_ZONE)].sum())
            elif ix is not None:
                n = ix.taille_de_zone(cle[2])
            else:
                n = sum(int((np.asarray(c.mm['d'][a:min(c.n, a + L)]) <= cle[2]).sum()) for a in range(0, c.n, L))
            self._zones_tailles[cle] = n
        return self._zones_tailles[cle]

    def chercher_centre(self, Z, couches, k, d_centre, seuil=None, centre=None):
        """Meilleurs k dans la zone du centre (d ≤ d_centre) ; seuil : nombre de points de la zone au-dessus.
        Une zone de plus de ZONE_MAX points n'est pas copiée en mémoire (d_centre proche de 1 : toute la couche, 17 Go) :
        elle est balayée avec le filtre d ≤ d_centre (ou les bornes de l'autre centre), mêmes résultats."""
        torch = self.torch
        m = Z.shape[0]
        tous, nb = [[] for _ in range(m)], np.zeros(m, dtype=np.int64)
        with torch.inference_mode():
            for nom in couches:
                Q = self.requetes(pour_couche(Z, nom))
                if self.taille_zone(nom, d_centre, centre) > self.ZONE_MAX:
                    if centre is None:
                        f = {'d_max': d_centre}
                    else:
                        smin = self.index.sim_de_d(d_centre) if self.index else 1 - d_centre
                        f = {'_centre': centre, '_bornes_centre': (smin, None)}
                    z = self.index.rangee if nom == 'oa' and self.index is not None else self.couches[nom]
                    lignes = getattr(z, 'lignes', None)
                    s, i, n = self.balayer(z, Q, k, False, f, compter=seuil)
                else:
                    z = self.zone_centre(nom, d_centre, centre)
                    if not z.n:
                        continue
                    lignes = z.lignes
                    s, i, n = self.balayer(z, Q, k, False, {}, compter=seuil)
                if n is not None:
                    nb += n
                for q in range(m):
                    tous[q] += [(float(s[q, 0, j]), nom, int(lignes[i[q, 0, j]]) if lignes is not None else int(i[q, 0, j]))
                                for j in range(k) if i[q, 0, j] >= 0]
        return [sorted(l, key=lambda x: -x[0])[:k] for l in tous], nb

    def couches_demandees(self, dem):
        voulues = dem.get('couche') or [c for c in COUCHES if c in self.couches]
        manquent = [c for c in voulues if c not in self.couches]
        if manquent:
            raise ValueError('couche non codée : %s (lancer « moteur.py codes »)' % ', '.join(manquent))
        return [c for c in COUCHES if c in voulues]

    # Les scores de deux couches ne se comparent pas : oa porte les codes de l'élève et voit la requête adaptée, sujets et
    # moissons ceux du grand modèle et la requête telle quelle. Mesuré les 22 et 23/12/2026, zone du centre : meilleur score
    # 0,92 pour une question tirée d'une publication, contre les publications ; 0,77 pour une question tirée d'une moisson,
    # contre les moissons. Triées ensemble, pour des questions tirées de publications : 16 des 2 000 premières places pour les
    # moissons. L'écart exact n'est pas établi (deux populations de tailles différentes). Donc : la première couche lue (oa)
    # fait la réponse, comme si elle était seule ; chaque autre couche a sa liste, dite par son nom, dans « autres_couches ».
    def dire_a_part(self, requetes, listes, par_cat, f):
        """listes : {couche: ce que rend chercher_codes} ; ajoute à chaque requête « autres_couches » : {couche: résultats}."""
        for nom, l in listes.items():
            for r, x in zip(requetes, self.mettre_en_forme(l, par_cat, f)):
                r.setdefault('autres_couches', {})[nom] = x

    # ------------------------------------------------ fiches : attributs, titres relus dans les parquet d'origine
    def cumul_groupes(self, chemin):
        import pyarrow.parquet as pq
        cle = (chemin, os.path.getmtime(chemin))
        if cle not in self._meta:
            md = pq.ParquetFile(chemin).metadata
            tailles = [md.row_group(r).num_rows for r in range(md.num_row_groups)]
            self._meta[cle] = np.concatenate([[0], np.cumsum(tailles)[:-1]]).astype(np.int64)
        return self._meta[cle]

    def lire_parquet(self, demandes):
        """demandes : [(chemin, lignes du fichier (triées), colonnes)] -> [{ligne: {colonne: valeur}}]. Lecture par groupe
        de lignes du parquet, en parallèle."""
        import concurrent.futures
        import pyarrow.parquet as pq
        travaux, res = [], [dict() for _ in demandes]
        for j, (chemin, locales, colonnes) in enumerate(demandes):
            cumul = self.cumul_groupes(chemin)
            rg = np.searchsorted(cumul, locales, 'right') - 1
            for r in np.unique(rg):
                travaux.append((j, chemin, int(r), locales[rg == r], locales[rg == r] - cumul[r], colonnes))

        def lire(t):
            j, chemin, r, locs, pos, cols = t
            with pq.ParquetFile(chemin) as pf:
                return j, locs, pf.read_row_group(r, columns=cols).take(pos).to_pylist()
        with concurrent.futures.ThreadPoolExecutor(8) as ex:
            for j, locs, lignes in ex.map(lire, travaux):
                res[j].update(zip(locs.tolist(), lignes))
        return res

    def fiches(self, paires):
        """{(couche, ligne)} -> {(couche, ligne): fiche}. Attributs depuis les tableaux, titres (et pour oa année,
        citations, exemplaires, type exacts) depuis les parquet d'origine."""
        from carte import TYPES_OA
        sortie, par = {}, {}
        for nom, l in paires:
            par.setdefault(nom, []).append(l)
        demandes, cibles = [], []
        for nom, lignes in par.items():
            c = self.couches[nom]
            L = np.unique(np.array(lignes, dtype=np.int64))
            att = {x: np.asarray(c.mm[x][L]) for x in ('dir', 'd', 'cat', 'an', 'theme', 'id', 'ex', 'cellule')}
            for j, l in enumerate(L.tolist()):
                an = int(att['an'][j])
                sortie[(nom, l)] = {'id': PREFIXE[nom] + str(int(att['id'][j])), 'couche': nom, 'titre': None,
                                    'annee': an + 1870 if an else None, 'citations': None,
                                    'exemplaires': int(att['ex'][j]), 'd': round(int(att['d'][j]) / 65535, 4),
                                    'direction': [round(int(x) / 32767, 4) for x in att['dir'][j]],
                                    'constellation': CLES[int(att['cat'][j]) & 7], 'theme': self.themes[int(att['theme'][j])],
                                    '_cellule': int(att['cellule'][j])}
            if getattr(self, '_centre_req', None) is not None:     # distance estimée au centre choisi
                Zl = normer(self.red.decoder(self.torch, self.torch.from_numpy(np.asarray(c.mm['code'][L])).to(self.dev), exact=True))
                s = cosinus(Zl, self._centre_req).cpu().numpy()
                for l, x in zip(L.tolist(), self.index.d_de_sim(s)):
                    sortie[(nom, l)]['d_centre'] = round(float(x), 4)
            if nom == 'oa' and self.index is not None:              # micro-thème (groupe de sens) de chaque publication
                for l, g in zip(L.tolist(), self.index.groupe_de(L).tolist()):
                    sortie[(nom, l)]['groupe'] = 'G%d' % g
                rb = self.richesse_de(L)                            # bits d'information du titre (filtre richesse_min)
                if rb is not None:
                    for l, x in zip(L.tolist(), rb.tolist()):
                        sortie[(nom, l)]['richesse'] = x
            if nom == 'oa' and self.index is not None and self.index.fiches is not None:   # fiches compressées (liens/)
                for l, x in self.index.fiches.lire(L).items():
                    sortie[(nom, l)].update({'titre': x['titre'], 'annee': x['annee'] or None, 'citations': x['cites'], 'exemplaires': x['n'],
                                             '_type': TYPES_OA[x['type']] if x['type'] < len(TYPES_OA) else None,
                                             '_source': x['source'], '_ligne_source': x['ligne_source']})
            elif nom == 'oa':
                fic = np.searchsorted(c.debuts, L, 'right') - 1
                for fi in np.unique(fic):
                    f = c.index['fichiers'][fi]
                    sel = L[fic == fi]
                    demandes.append((os.path.join(PLACES, f['nom']), sel - f['debut'], ['id', 'titre', 'cites', 'annee', 'n', 'type']))
                    cibles.append((nom, sel, f))
            elif nom == 'sujets' and c.titres:
                for l in L.tolist():
                    sortie[(nom, l)]['titre'] = c.titres['noms'][int(c.mm['id'][l])]
                    sortie[(nom, l)]['_ref'] = c.titres['refs'][int(c.mm['id'][l])]
            elif nom == 'moissons' and self.edition:
                for l, titre, url, type_, source in zip(L.tolist(), *self.edition.textes_moissons(L.tolist())):
                    sortie[(nom, l)].update({'titre': titre, '_url': url, '_type': type_, 'source': source})
            elif nom == 'moissons' and c.source_refaite():       # refait pendant que le service tourne
                for l in L.tolist():
                    sortie[(nom, l)]['alerte'] = 'moissons.parquet refait depuis « codes » : titre non lu ; relancer « codes », puis le service'
            elif nom == 'moissons' and os.path.exists(F_MOISSONS):
                rangs = np.asarray(c.mm['id'][L]).astype(np.int64)
                o = np.argsort(rangs)
                demandes.append((F_MOISSONS, rangs[o], ['titre', 'url', 'type_source', 'fichier']))
                cibles.append((nom, L[o], None))
        for (nom, sel, f), lu in zip(cibles, self.lire_parquet(demandes)):
            for l, loc in zip(sel.tolist(), (sel - f['debut']).tolist() if f else np.asarray(self.couches[nom].mm['id'][sel]).astype(np.int64).tolist()):
                x, fi = lu.get(loc), sortie[(nom, l)]
                if x is None:
                    continue
                fi['titre'] = x['titre']
                if nom == 'oa':
                    if x['id'] != int(fi['id'][1:]):
                        fi['alerte'] = 'places/%s a changé depuis « codes » : titre non fiable' % f['nom']
                    fi.update({'annee': x['annee'] or None, 'citations': x['cites'], 'exemplaires': x['n'],
                               '_type': TYPES_OA[x['type']] if x['type'] < len(TYPES_OA) else None,
                               '_source': f['nom'], '_ligne_source': loc})
                else:
                    fi.update({'_url': x['url'], '_type': x['type_source'], 'source': x.get('fichier')})      # le fichier de récolte : « portable.py sources » dit sa licence
        return sortie

    @staticmethod
    def publique(fiche, score=None):
        """Fiche sans les champs internes (préfixés _), avec le score."""
        r = {k: v for k, v in fiche.items() if not k.startswith('_')}
        r['score'] = None if score is None else round(score, 4)
        return r

    def mettre_en_forme(self, listes, par_cat, f):
        """listes : [requête][groupe] -> [(score, couche, ligne)] ; rend [requête] -> liste ou {constellation: liste}."""
        fiches = self.fiches({(nom, l) for groupes in listes for liste in groupes for _, nom, l in liste})
        sortie = []
        for groupes in listes:
            rendus = []
            for liste in groupes:
                r = []
                for s, nom, l in liste:
                    fi = fiches[(nom, l)]
                    if f.get('cites_min') and nom == 'oa' and (fi['citations'] or 0) < f['cites_min']:
                        continue                                # le filtre sur un octet est approché : on finit exactement
                    r.append(self.publique(fi, s))
                rendus.append(r)
            if par_cat:
                gardees = f.get('cat') or CLES
                sortie.append({CLES[g]: rendus[g] for g in range(8) if CLES[g] in gardees})
            else:
                sortie.append(rendus[0])
        return sortie

    # ------------------------------------------------ les commandes
    def trouver(self, ident):
        """« W123 », « 123 », « S12 », « M345 » -> (couche, ligne)."""
        x = re.fullmatch(r'([WSMwsm]?)(\d{1,19})', ident.strip())
        if not x:
            raise ValueError('identifiant illisible : %s (attendu W123, S12 ou M345)' % ident)
        nom = {'': 'oa', 'w': 'oa', 's': 'sujets', 'm': 'moissons'}[x.group(1).lower()]
        num = int(x.group(2))
        if nom not in self.couches:
            raise ValueError('couche %s non codée' % nom)
        c = self.couches[nom]
        if nom != 'oa':
            l = bisect.bisect_left(c.mm['id'], num)             # croissants ; une édition n'a pas toutes les fiches récoltées, et leur garde leur numéro
            if l >= c.n or int(c.mm['id'][l]) != num:
                raise ValueError('pas de %s%d%s' % (PREFIXE[nom], num, self.edition.laissees() if self.edition and nom == 'moissons' else ''))
            return nom, l
        if num >= 1 << 63:                                      # hors de int64 : numpy convertirait les 312 M identifiants en réels
            raise ValueError('W%d n\'est pas dans les publications codées' % num)
        if self.edition:
            l = self.edition.trouver(num)
            if l < 0:
                raise ValueError('W%d n\'est pas dans les publications codées' % num)
            return nom, l
        f_rang = os.path.join(c.dossier, 'gardes_rang.npy')
        if os.path.exists(F_IDS) and os.path.exists(f_rang):
            ids = np.load(F_IDS, mmap_mode='r')
            p = int(np.searchsorted(ids, ids.dtype.type(num)))
            if p < len(ids) and int(ids[p]) == num:
                l = int(np.load(f_rang, mmap_mode='r')[p]) - 1
                if 0 <= l < c.n and int(c.mm['id'][l]) == num:
                    return nom, l
            raise ValueError('W%d n\'est pas dans les publications codées' % num)
        for a in range(0, c.n, 1 << 24):                       # sans la table de rangs : parcours
            t = np.flatnonzero(np.asarray(c.mm['id'][a:min(c.n, a + (1 << 24))]) == num)
            if len(t):
                return nom, a + int(t[0])
        raise ValueError('W%d n\'est pas dans les publications codées' % num)

    def cmd_chercher(self, dem, t):
        couches, par = self.couches_demandees(dem), dem.get('par') == 'cat'
        Z = self.lire_requetes(dem['textes'], dem.get('requete') if 'oa' in couches else 'grand')
        t['lecture_s'] = time.time()
        k = dem.get('relire') or dem['k']                       # relire : tous les titres lus sont rendus ici, puis triés par relire()
        kv = -(-k // 2) if dem.get('relire') else k             # et chaque voie en apporte la moitié
        listes = self.chercher_codes(Z, couches[:1], kv, par, dem)
        a_part = {nom: self.chercher_codes(Z, [nom], min(dem['k'], AUTRES_K), par, dem) for nom in couches[1:]}
        if dem.get('mots') and 'oa' in couches:                 # deux voies : le sens et les mots, chacune son tour
            voies = [[None] * len(g) for g in listes]
            for q, groupes in enumerate(listes):
                for g in range(len(groupes)):
                    if not par or not dem.get('cat') or CLES[g] in dem['cat']:
                        m = self.par_mots(dem['textes'][q], kv, dict(dem, cat=[CLES[g]]) if par else dem)
                        groupes[g], voies[q][g] = self.deux_voies(groupes[g], m, k, Z[q:q + 1])
        t['recherche_s'] = time.time()
        res = self.mettre_en_forme(listes, par, dem)
        if dem.get('mots') and 'oa' in couches:
            res = [{c: self.dire_voies(l, voies[q][CLES.index(c)]) for c, l in r.items()} if par else self.dire_voies(r, voies[q][0])
                   for q, r in enumerate(res)]
        cle = 'par_constellation' if par else 'resultats'
        requetes = [{'texte': x[:200], cle: r} for x, r in zip(dem['textes'], res)]
        self.dire_a_part(requetes, a_part, par, dem)
        return {'requetes': requetes, **self.dire_requete(dem, couches, Z)}

    def relire(self, dem, r):
        """Seconde moitié de « chercher --relire N » : trie les titres trouvés par leur ressemblance avec l'idée, tous lus en
        entier par le grand modèle (1 024 nombres, pas les 48 du code), et garde les k premiers. À part de repondre : cela
        dure des secondes sur processeur, et le service le fait hors du verrou des recherches. Sans « relire » : rend r tel quel.
        Mesure et règle : rapport du moteur du 22/12/2026, étude du classement."""
        if not dem.get('relire'):
            return r
        t0 = time.time()
        for texte, q in zip(dem['textes'], r['requetes']):
            l = q['resultats']
            lus = [texte] + [' '.join((x['titre'] or '').split())[:600] for x in l]
            V, ordre = [None] * len(lus), sorted(range(len(lus)), key=lambda i: -len(lus[i]))   # longueurs voisines ensemble
            for a in range(0, len(lus), 32):
                with self.verrou_modele:                        # rendu entre deux lots : les autres demandes lisent leurs textes
                    E = self.grand().plonger([lus[i] for i in ordre[a:a + 32]], lot=32, longueur=512, bavard=False)
                for i, v in zip(ordre[a:a + 32], E.astype(np.float32)):
                    V[i] = v
            s = np.stack(V[1:]) @ V[0] if l else np.zeros(0)
            q['resultats'] = [dict(l[i], score_relu=round(float(s[i]), 4)) for i in np.argsort(-s, kind='stable')[:dem['k']]]
            q['titres_relus'] = len(l)
        if dem.get('champs'):
            r['requetes'] = elaguer(r['requetes'], set(dem['champs']) | {'id'})
        if 'lecture' in r:
            r['lecture'] += LECTURE_RELUE
        r['durees'].update(relire_s=round(time.time() - t0, 3), total_s=round(r['durees']['total_s'] + time.time() - t0, 3))
        return r

    def dire_requete(self, dem, couches, Z):
        """Champs communs aux réponses parties d'un texte : la forme de la requête oa et la lecture."""
        return {**({'requete': self.forme_requete(dem.get('requete'))} if 'oa' in couches else {}),
                **({'avertissements': douteux} if (douteux := self.mots_douteux(self.textes_de(dem))) else {}),
                'lecture': LECTURE + (LECTURE_ADAPTEE if Z is not None and Z.ndim == 3 else '') + (LECTURE_AUTRES if len(couches) > 1 else '')}

    @staticmethod
    def textes_de(dem):
        """Les textes d'une demande, d'où qu'ils viennent (chercher, mesurer, ponts, chemin)."""
        bouts = [x for x in (dem.get('depart'), dem.get('arrivee')) if x and not re.fullmatch(r'\s*([WSMGwsmg]\d{1,19}|centre|d[eé]faut)\s*', x)]
        return (dem.get('textes') or []) + (dem.get('mecanismes') or []) + bouts

    def cmd_titre(self, dem, t):
        """Publications oa portant exactement ces titres (table des titres de liens.py), les plus citées d'abord."""
        import liens
        if self.index is None or self.index.titres is None or self.index.fiches is None:
            raise ValueError('pas de table des titres : lancer « moteur.py liens --etapes fiches » puis « --etapes titres »')
        k, table, trouves, nombres = dem['k'], self.index.titres, [], []
        textes = [portable.titre_montre(x) for x in dem['textes']] if self.edition else dem['textes']      # une édition a retiré les adresses mail et les numéros des titres
        for texte, cle in zip(textes, liens.cles_textes(textes)):
            L, normal = table.lignes(cle, 4 * k + 60), liens.titre_normal(texte)
            lus = self.index.fiches.lire(L[:4 * k + 60])         # relus : la table ne garde qu'une partie de la clé
            bons = [l for l in L[:4 * k + 60].tolist() if liens.titre_normal(lus[l]['titre']) == normal]
            pareils = {l for l in bons if lus[l]['titre'].strip() == texte.strip()}
            nombres.append(len(bons) if len(L) <= 4 * k + 60 else len(L))
            trouves.append([(l, l in pareils) for l in sorted(bons, key=lambda l: l not in pareils)[:k]])   # tri stable
        t['recherche_s'] = time.time()
        fiches = self.fiches({('oa', l) for liste in trouves for l, _ in liste})
        sortie = []
        for texte, liste, n in zip(dem['textes'], trouves, nombres):
            res = []
            for l, pareil in liste:
                r = self.publique(fiches[('oa', l)])
                del r['score']
                res.append(dict(r, lettre_a_lettre=pareil))
            sortie.append({'texte': texte[:200], 'trouve': bool(res), 'nombre': n, 'resultats': res})
        return {'requetes': sortie,
                'lecture': 'Titre exact : mêmes lettres et mêmes chiffres dans le même ordre (casse, accents, ponctuation, espaces et '
                           'balises ignorés) ; lettre_a_lettre : identique au signe près. nombre : publications portant ce titre, les '
                           'plus citées d\'abord (le dédoublonnage a déjà réuni celles de même titre et même thème : « exemplaires »). '
                           'Rien de trouvé ne prouve pas l\'absence : faute de frappe, sous-titre en plus ou en moins, traduction, ou '
                           'publication hors de la couche oa — essayer chercher.'}

    def vecteur_point(self, nom, l):
        torch = self.torch
        return self.red.decoder(torch, torch.from_numpy(np.array(self.couches[nom].mm['code'][l:l + 1])).to(self.dev), exact=True)

    def cmd_voisins(self, dem, t):
        nom, l = self.trouver(dem['id'])
        k = dem['k']
        t['lecture_s'] = time.time()
        filtres = any(dem.get(x) is not None for x in ('cat', 'd_min', 'd_max', 'annee_min', 'annee_max', 'cites_min', 'couche', 'par',
                                                       'richesse_min'))
        ix = self.index
        source, a_part = 'recherche', {}
        # Par défaut : l'index (rappel@20 ≈ 0,96 mesuré, ~10 ms). --graphe : le graphe précalculé (< 1 ms, rappel@16 0,82 mesuré
        # sur 312 M) — fait pour les parcours en série (langage), pas pour une lecture unique.
        if dem.get('graphe') and ix is not None and ix.graphe is not None and not filtres and not dem.get('exact') and k <= ix.K \
                and (nom == 'oa' or nom in ix.couches):
            if nom == 'oa':
                liste = [(s, 'oa', x) for s, x in ix.voisins(l)][:k]
            else:
                lignes = np.asarray(ix.couches[nom][0][l]).astype(np.int64)
                Zv = self.red.decoder(self.torch, self.torch.from_numpy(np.asarray(self.couches['oa'].mm['code'][np.sort(lignes)])).to(self.dev), exact=True)
                s = cosinus(Zv, self.vecteur_point(nom, l)[0]).cpu().numpy()
                liste = sorted([(float(x), 'oa', int(y)) for x, y in zip(s, np.sort(lignes))], key=lambda x: (-x[0], int(self.couches['oa'].mm['id'][x[2]])))[:k]
            listes, source = [[liste]], 'graphe'
        else:
            couches, z = self.couches_demandees(dem), self.vecteur_point(nom, l)
            proches = lambda c, k: [[[x for x in liste if (x[1], x[2]) != (nom, l)][:k] for liste in groupes] for groupes in   # noqa: E731
                                    self.chercher_codes(z, [c], k + 1, dem.get('par') == 'cat', dem)]
            listes, a_part = proches(couches[0], k), {c: proches(c, min(k, AUTRES_K)) for c in couches[1:]}
        t['recherche_s'] = time.time()
        res = self.mettre_en_forme(listes, dem.get('par') == 'cat', dem)[0]
        point = self.publique(self.fiches({(nom, l)})[(nom, l)])
        lecture = LECTURE + (LECTURE_AUTRES if a_part else '')
        if source == 'graphe':
            lecture += (' Voisins lus dans le graphe précalculé, version %d (K = %d, rappel mesuré dans liens.log) ; score = '
                        'ressemblance recalculée depuis les deux codes. Plus rapide que la recherche ; sans --graphe : '
                        'recherche par l\'index.' % (ix.graphe.version, ix.K))
        sortie = {'point': point, 'source': source, 'par_constellation' if dem.get('par') == 'cat' else 'resultats': res}
        self.dire_a_part([sortie], a_part, dem.get('par') == 'cat', dem)
        return dict(sortie, lecture=lecture)

    # ------------------------------------------------ centre, groupes
    def centre_defaut(self):
        if getattr(self, '_z0', None) is None:
            import liens
            self._z0 = liens.centre_defaut(self.torch, self.red)
        return self._z0

    def centre_choisi(self, dem):
        """{'nom', 'vecteur' (numpy D, norme 1), 'defaut'} : le centre de la carte, ou un texte, un point, un groupe."""
        x = (dem.get('centre') or '').strip()
        if not x or x.lower() in ('defaut', 'défaut', 'centre'):
            return {'nom': REGLAGES['centre']['nom'], 'vecteur': self.centre_defaut(), 'defaut': True}
        if not hasattr(self, '_centres'):
            self._centres = {}
        if x not in self._centres:
            b = self.resoudre_bout(x, None)
            if len(self._centres) >= 32:
                self._centres.pop(next(iter(self._centres)))
            self._centres[x] = {'nom': b['nom'], 'vecteur': b['z'].astype(np.float32), 'defaut': False, 'id': b.get('id')}
        return self._centres[x]

    def resoudre_bout(self, x, centre, forme='grand'):
        """Un bout de chemin ou un centre : identifiant W/S/M/G, « centre », ou texte. Rend {'nom', 'z', 'soi', 'id', …} ;
        z : (D,), ou (2, D) pour un texte lu en requête adaptée (pour_couche)."""
        torch = self.torch
        x = x.strip()
        if x.lower() in ('centre', 'defaut', 'défaut'):
            c = centre or self.centre_choisi({})
            return {'type': 'centre', 'nom': c['nom'], 'z': c['vecteur'], 'soi': None, 'd': 0.0}
        if re.fullmatch(r'[Gg]\d{1,9}', x):
            g = int(x[1:])
            if self.index is None or g >= self.index.C:
                raise ValueError('pas de groupe %s' % x)
            reps = [int(r) for r in self.index.stats['reps'][g] if r != 0xFFFFFFFF]
            fi = self.fiches({('oa', reps[0])})[('oa', reps[0])] if reps else {}
            return {'type': 'groupe', 'id': 'G%d' % g, 'nom': 'groupe G%d : %s' % (g, fi.get('titre')), 'z': self.index.centres[g].copy(),
                    'soi': None, 'd': fi.get('d'), 'direction': fi.get('direction')}
        if re.fullmatch(r'[WSMwsm]\d{1,19}', x):
            nom, l = self.trouver(x)
            z = normer(self.vecteur_point(nom, l))[0].cpu().numpy()
            fi = self.fiches({(nom, l)})[(nom, l)]
            return {'type': 'point', 'id': fi['id'], 'nom': fi.get('titre') or fi['id'], 'z': z, 'soi': (nom, l), 'fiche': self.publique(fi)}
        d, D, _, _ = self.places_de([x])
        z = normer(self.lire_requetes([x], forme))[0].cpu().numpy()
        return {'type': 'texte', 'nom': x[:200], 'z': z, 'soi': None, 'd': round(float(d[0]), 4),
                'direction': [round(float(v), 4) for v in D[0]]}

    def cmd_centre(self, dem, t):
        c = self.centre_choisi(dem)
        r = {'nom': c['nom'], 'vecteur': [round(float(v), 6) for v in c['vecteur']]}
        return {'centre': r, 'lecture': 'vecteur réduit de norme 1 dans l\'espace de reduction.npz (avant « echelle ») : '
                                         'ressemblance d\'un point = Σ code_i × echelle_i × vecteur_i (≈ cosinus).'}

    def decrire_groupe(self, g, fiches=None):
        ix = self.index
        cat = ix.cat[g]
        an = [int(x) + 1870 if x else None for x in ix.stats['an'][g]]
        return {'id': 'G%d' % g, 'taille': int(ix.tailles[g]), 'qualite': int(ix.nq[g]),
                'constellation': CLES[int(cat.argmax())], 'part_constellation': round(float(cat.max() / max(1, cat.sum())), 3),
                'theme': self.themes[int(ix.stats['theme'][g])], 'part_theme': round(int(ix.stats['theme_part'][g]) / 255, 3),
                'annees': {'q1': an[0], 'mediane': an[1], 'q3': an[2]}, 'd_moyen': round(int(ix.stats['d'][g]) / 65535, 4)}

    def cmd_groupe(self, dem, t):
        ix = self.index
        if ix is None:
            raise ValueError('pas d\'index : %s' % self.index_raison)
        x = re.fullmatch(r'[Gg](\d{1,9})', dem['id'])
        if not x or int(x.group(1)) >= ix.C:
            raise ValueError('groupe inconnu : %s (G0 … G%d)' % (dem['id'], ix.C - 1))
        g = int(x.group(1))
        voisins = [(int(h), float(s), int(ix.gl[g, j]) if ix.graphe is not None else None)
                   for j, (h, s) in enumerate(zip(ix.gv[g], ix.gs[g])) if h != g][:dem.get('k') or 10]
        reps = {h: [int(r) for r in ix.stats['reps'][h] if r != 0xFFFFFFFF] for h in [g] + [v[0] for v in voisins]}
        fiches = self.fiches({('oa', r) for h, rs in reps.items() for r in (rs if h == g else rs[:1])})
        t['recherche_s'] = time.time()
        r = self.decrire_groupe(g)
        r['representants'] = [self.publique(fiches[('oa', x)]) for x in reps[g]]
        r['voisins'] = [dict(self.decrire_groupe(h), ressemblance_centres=round(s, 4), liens_point_a_point=nl,
                             representant=(fiches[('oa', reps[h][0])]['titre'] if reps[h] else None)) for h, s, nl in voisins]
        v2 = ix.graphe is not None and getattr(ix.graphe, 'version', 1) != 1
        return {'groupe': r, 'lecture': 'Groupe de sens (k-moyennes sur les codes) : représentants = les plus cités parmi la moitié la '
                                        'plus proche du centre du groupe ; liens_point_a_point = liens du graphe des voisins (K = %d par point) '
                                        'qui vont de ce groupe vers ce voisin%s.'
                                        % (ix.K, ', comptés sur le graphe version 1 (le graphe lu est la version 2)' if v2 else '')}

    def cmd_situer(self, dem, t):
        d, D, cat, th = self.places_de(dem['textes'])
        Z = self.lire_requetes(dem['textes'], 'grand')
        t['lecture_s'] = time.time()
        cel = cellules(D, d)
        proches = [[] for _ in dem['textes']]
        if 'sujets' in self.couches:
            listes = self.chercher_codes(Z, ['sujets'], 5, False, {})
            proches = self.mettre_en_forme(listes, False, {})
        t['recherche_s'] = time.time()
        sortie = [{'texte': x[:200], 'd': round(float(d[i]), 4), 'direction': [round(float(v), 4) for v in D[i]],
                   'cellule': int(cel[i]), 'constellation': CLES[int(cat[i]) & 7],
                   'themes_proches': [self.themes[int(j)] for j in th[i]], 'sujets_proches': proches[i]} for i, x in enumerate(dem['textes'])]
        cc = self.centre_choisi(dem) if dem.get('centre') else None
        if cc is not None and not cc['defaut'] and self.index is not None:   # comme mesurer : distance estimée au centre choisi
            s = cosinus(normer(Z), cc['vecteur']).cpu().numpy()
            for r, x in zip(sortie, self.index.d_de_sim(s)):
                r['d_centre_choisi'] = round(float(x), 4)
        return {'requetes': sortie}

    def cmd_point(self, dem, t):
        nom, l = self.trouver(dem['id'])
        fi = self.fiches({(nom, l)})[(nom, l)]
        r = self.publique(fi)
        r.update({'cellule': fi['_cellule'], 'ligne': l if nom == 'oa' else int(fi['id'][1:]), 'type': fi.get('_type')})
        for cle in ('_source', '_ligne_source', '_url', '_ref'):
            if cle in fi:
                r[cle[1:]] = fi[cle]
        r['code'] = np.asarray(self.couches[nom].mm['code'][l]).tolist()
        if self.edition and nom == 'oa':
            r['ligne'] = None
            return {'point': r, 'lecture': 'édition portable : sans le fichier ni la ligne d\'origine (source, ligne_source, ligne)'}
        return {'point': r}

    @staticmethod
    def plus_cites(tete, octets, debut, k):
        """Les k plus hauts octets de citations, bloc après bloc, avec tous les ex æquo du dernier. tete : (octets, lignes) déjà retenus ; octets : ceux de
        ce bloc, −1 pour un point écarté ; debut : sa première ligne."""
        seuil = max(0, int(octets.topk(min(k, len(octets)))[0][-1]))
        l = (octets >= seuil).nonzero()[:, 0]
        o, l = np.append(tete[0], octets[l].cpu().numpy().astype(np.int64)), np.append(tete[1], debut + l.cpu().numpy().astype(np.int64))
        bon = o >= np.partition(o, -k)[-k] if len(o) > k else slice(None)
        return o[bon], l[bon]

    def premiers_numeros(self, nom, tete, k):
        """Les lignes des k premiers de plus_cites ; entre les ex æquo du dernier, le plus petit numéro. Les numéros ne se lisent qu'ici : la taille des
        blocs, qui suit la mémoire de la machine, ne change ni la réponse ni ce qui est lu."""
        o, l = tete
        if len(o) > k:
            dernier = o == o.min()
            l = np.append(l[~dernier], l[dernier][np.argsort(self.numeros(nom, l[dernier]), kind='stable')[:k - int((~dernier).sum())]])
        return l.tolist()

    def cmd_region(self, dem, t):
        torch = self.torch
        zone = {}
        u = None
        if dem.get('cellule') is not None:
            zone['cellule'] = dem['cellule']
        else:
            if dem.get('textes'):
                u = self.places_de(dem['textes'][:1])[1][0].astype(np.float64)
                zone['texte'] = dem['textes'][0][:200]
            else:
                u = np.array(dem['direction'], dtype=np.float64)
                u = u / (math.sqrt(u[0] * u[0] + u[1] * u[1] + u[2] * u[2]) + 1e-12)
            zone.update({'direction': [round(float(x), 4) for x in u], 'angle': dem['angle']})
        zone.update({x: dem[x] for x in ('d_min', 'd_max') if dem.get(x) is not None})
        t['lecture_s'] = time.time()
        # Comme les autres requêtes : avec --centre, d_min / d_max se mesurent depuis ce centre (bornes de ressemblance,
        # codes lus) ; citations et richesse ne valent que pour oa (les autres couches n'en ont pas) ; la richesse est lue
        # dans l'ordre d'origine (liens/richesse_lignes.npy).
        fc = self.filtre_centre(dict(dem))
        bornes = fc.get('_bornes_centre')
        if bornes is not None:
            zone['d_mesuree_depuis'] = 'centre choisi (étalon)'
            Qc = self.requetes(torch.as_tensor(fc['_centre'], dtype=torch.float32, device=self.dev)[None, :])
        n, par_cat = 0, np.zeros(8, np.int64)
        par_an, par_theme = np.zeros(256, np.int64), np.zeros(len(self.themes), np.int64)
        cites_k = []
        with torch.inference_mode():
            for nom in self.couches_demandees(dem):
                c = self.couches[nom]
                f = fc if nom == 'oa' else {x: v for x, v in fc.items() if x not in ('cites_min', 'richesse_min')}
                if nom == 'oa' and f.get('richesse_min') and self.richesse_lisible():
                    c = copy.copy(c)                            # vue de la couche avec la colonne richesse en plus
                    c.mm = dict(c.mm, richesse=self.index.richesse_lignes)
                noms = sorted({'d', 'cat', 'an', 'cites', 'theme', 'cellule' if u is None else 'dir'}
                              | {x for x in self.colonnes_filtre(f) if x in c.mm} | ({'code'} if bornes is not None else set()))
                tete = [np.zeros(0, np.int64)] * 2
                seuil = round(math.cos(math.radians(dem['angle'])), 12) * 32767
                for a, b, col in self.blocs(c, noms):
                    ok = self.masque(col, f)
                    if u is None:
                        zone_ok = col['cellule'] == dem['cellule']
                    else:                                       # trois produits et deux sommes, toujours dans le même ordre : pareil sur toute machine
                        x, y, z = (col['dir'][:, j].double() * float(u[j]) for j in range(3))
                        zone_ok = x.add_(y).add_(z) >= seuil
                    ok = zone_ok if ok is None else ok & zone_ok
                    if bornes is not None:
                        sc = self.produits(Qc, col['code'])[0]
                        if bornes[0] is not None:
                            ok &= sc >= bornes[0]
                        if bornes[1] is not None:
                            ok &= sc <= bornes[1]
                    nb = int(ok.sum())
                    if not nb:
                        continue
                    n += nb
                    par_cat += torch.bincount(col['cat'][ok].long(), minlength=8)[:8].cpu().numpy()
                    par_an += torch.bincount(col['an'][ok].long(), minlength=256).cpu().numpy()
                    par_theme += torch.bincount(col['theme'][ok].int().__and__(0xFFFF).long(), minlength=len(self.themes))[:len(self.themes)].cpu().numpy()
                    tete = self.plus_cites(tete, torch.where(ok, col['cites'].int(), -1), a, 50)
                cites_k += [(nom, l) for l in self.premiers_numeros(nom, tete, 50)]
        t['recherche_s'] = time.time()
        fiches = self.fiches(set(cites_k))
        plus = sorted((self.publique(fiches[x]) for x in cites_k), key=lambda r: (-(r['citations'] or 0), COUCHES.index(r['couche']), int(r['id'][1:])))[:10]
        annees = {('inconnue' if j == 0 else str(1870 + j)): int(par_an[j]) for j in range(256) if par_an[j]}
        top = np.argsort(-par_theme, kind='stable')[:15]          # à égalité, le plus petit numéro de thème
        return {'zone': zone, 'effectif': int(n), 'par_constellation': {CLES[j]: int(par_cat[j]) for j in range(8)},
                'par_annee': annees, 'themes': [{'theme': self.themes[j], 'n': int(par_theme[j])} for j in top if par_theme[j] and j],
                'plus_citees': plus}

    def cmd_etat(self, dem, t):
        torch = self.torch
        couches = {}
        for nom, c in self.couches.items():
            couches[nom] = {'lignes': c.n, 'lignes_prevues': c.index['n'], 'complet': c.complet,
                            'fichiers': len(c.index['fichiers']), 'fichiers_faits': len(c.index['faits']),
                            'codes_ecrits_le': c.index.get('date'), 'sources_changees_depuis': len(c.perimes),
                            'disque_go': go(c.disque()), 'a_demeure_gpu': {x: c.res_n[x] for x in c.res_n},
                            'ram_epinglee': {x: c.n - c.hote[x][0] for x in c.hote}}
        mem = {'ram_libre_go': go(ram_libre())}
        rss = ram_processus()
        if rss:
            mem['ram_processus_go'] = go(rss)
        if self.cuda:
            libre, _, _, _ = memoire_gpu(torch)
            mem.update({'gpu_alloue_go': go(torch.cuda.memory_allocated()), 'gpu_reserve_go': go(torch.cuda.memory_reserved()),
                        'gpu_libre_go': go(libre)})
        fichiers = {os.path.basename(x): date_fichier(x) for x in (F_RED, F_CARTE, F_ELEVE_PT, F_IDS)}
        return {**({'edition': self.edition.dire()} if self.edition else {}), 'reduction': {'D': self.red.D, 'normaliser': self.red.normaliser, 'ecrite_le': self.red.date,
                              'fidelite': [x for x in self.red.tableau if x['D'] == self.red.D and x['normaliser'] == self.red.normaliser]},
                'politique': self.pol, 'couches': couches, 'memoire': mem,
                'index': ({'groupes': self.index.C, 'K': self.index.K, 'graphe': self.index.graphe is not None,
                           'mesures': self.index.etat.get('mesures'), 'construit': {e: v.get('fini') for e, v in self.index.etat['etapes'].items()}}
                          if self.index else {'absent': self.index_raison}),
                'modele': {'charge': self._grand is not None, 'appareil': self.pol.get('modele'), 'nom': REGLAGES['modele']},
                'fichiers': fichiers}

    # ------------------------------------------------ mesurer, ponts : appuis pour les notes des agents (methodologie.md)
    def couches_preuve(self, dem):
        if dem.get('couche'):
            return self.couches_demandees(dem)
        voulues = [c for c in COUCHES_PREUVE if c in self.couches]
        if not voulues:
            raise ValueError('aucune couche de preuve codée (oa, moissons) : lancer « moteur.py codes »')
        return voulues

    def ans_couche(self, nom):
        """Répartition des années (octet an) de toute une couche, calculée une fois."""
        if nom not in self._ans:
            c, L = self.couches[nom], 1 << 24
            if self.cuda and 'an' in c.gpu:
                h = self.torch.bincount(c.gpu['an'].long(), minlength=256).cpu().numpy()
            else:
                h = sum(np.bincount(np.asarray(c.mm['an'][a:min(c.n, a + L)]), minlength=256) for a in range(0, c.n, L))
            self._ans[nom] = np.asarray(h, dtype=np.int64)
        return self._ans[nom]

    @staticmethod
    def part_recente(h, an_courant):
        """h : effectifs par octet d'année ; part des trois dernières années parmi les années connues. Une année à venir
        (projet qui commence en 2027, date fausse) compte parmi les connues, pas parmi les récentes."""
        connues = int(h[1:].sum())
        recent = int(h[max(1, an_courant - 2 - 1870):an_courant + 1 - 1870].sum())
        return round(recent / connues, 4) if connues else None

    def position_point(self, nom, l):
        c = self.couches[nom]
        return {'d': round(int(c.mm['d'][l]) / 65535, 4), 'direction': [round(int(x) / 32767, 4) for x in c.mm['dir'][l]],
                'cellule': int(c.mm['cellule'][l]), 'constellation': CLES[int(c.mm['cat'][l]) & 7]}

    def cmd_mesurer(self, dem, t):
        torch = self.torch
        lues = self.couches_preuve(dem)
        couches = lues[:1]                                      # tout ce qui suit parle d'elle seule ; les autres : mesurer_a_part
        dc, N, k = dem.get('d_centre', 0.35), dem.get('n', 2000), dem['k']
        elements, Zs = [], []
        if dem.get('textes'):
            d, D, cat, _ = self.places_de(dem['textes'])
            cel = cellules(D, d)
            Zt = self.lire_requetes(dem['textes'], dem.get('requete') if 'oa' in couches else 'grand')
            for i, x in enumerate(dem['textes']):
                elements.append(({'element': x[:200], 'position': {'d': round(float(d[i]), 4), 'direction': [round(float(v), 4) for v in D[i]],
                                                                    'cellule': int(cel[i]), 'constellation': CLES[int(cat[i]) & 7]}}, None))
                Zs.append(Zt[i:i + 1])
        for ident in dem.get('ids') or []:
            nom, l = self.trouver(ident)
            elements.append(({'element': ident, 'position': self.position_point(nom, l)}, (nom, l)))
            Zs.append(self.vecteur_point(nom, l))
        adapte = any(z.ndim == 3 for z in Zs)                    # un point (son code) : le même pour toutes les couches
        Z = torch.cat([z if z.ndim == 3 or not adapte else z[:, None].expand(-1, 2, -1) for z in Zs])
        t['lecture_s'] = time.time()
        cc = self.centre_choisi(dem)
        rm = dem.get('richesse_min') if self.richesse_lisible() else None
        seuil = dem.get('seuil') if dem.get('seuil') is not None else SEUIL_PRESENCE[
            'moissons' if couches == ['moissons'] else 'adaptee' if Z.ndim == 3 else 'grand']
        couvre = bool(dem.get('textes')) and 'oa' in couches and self.mots() is not None and self.index.fiches is not None
        ks = max(k, COUVERTURE_TITRES) if couvre else k         # couverture : les mots d'une idée dans les titres proches
        art, nb = self.chercher_centre(Z, couches, (3 * ks if rm else ks) + 1, dc, seuil, None if cc['defaut'] else cc['vecteur'])
        if rm:                                                  # art antérieur : titres vides écartés (comptés)
            ecartes = []
            for j, liste in enumerate(art):
                lo = [x[2] for x in liste if x[1] == 'oa']
                co = self.couches['oa'].mm['cites']
                r = dict(zip(lo, pauvres(np, np.round(2 * self.richesse_de(lo)), np.asarray(co[np.array(lo, np.int64)]),
                                         int(math.ceil(2 * rm - 1e-9))).tolist())) if lo else {}
                for l in self.titres_un_mot([l for l in lo if not r[l]][:ks + 30]):   # seuls les premiers peuvent servir
                    r[l] = True
                art[j] = [x for x in liste if x[1] != 'oa' or not r[x[2]]]
                ecartes.append(len([x for x in liste[:k + 1] if x[1] == 'oa' and r[x[2]]]))
            self._richesse_appels.append(ecartes)
        proches = self.chercher_codes(Z, couches, N + 1, False, {'exact': dem.get('exact'), 'richesse_min': rm})
        if not cc['defaut'] and self.index is not None:         # distance de chaque élément au centre choisi
            Zg = Z if Z.ndim == 2 else Z[:, 1]                  # texte tel quel, comme le centre
            s = cosinus(normer(Zg), cc['vecteur']).cpu().numpy()
            for (el, _), x in zip(elements, self.index.d_de_sim(s)):
                el['position']['d_centre_choisi'] = round(float(x), 4)
        t['recherche_s'] = time.time()
        an_courant = time.localtime().tm_year
        h_couche = sum(self.ans_couche(nom) for nom in couches)
        zone, partout = ([[x[2] for x in liste if x[1] == 'oa'][:COUVERTURE_TITRES] for liste in ls] for ls in (art, [p[0] for p in proches]))
        # la moitié des titres lus vient des mots de l'idée : dès que l'index des mots est là, sauf « mots » : faux
        par_les_mots = couvre and (self.index_mots() is not None if dem.get('mots') is None else dem['mots'])
        chemin = 'sens et mots' if par_les_mots else 'sens'
        if par_les_mots:
            f_mots, c2 = {'richesse_min': rm}, COUVERTURE_TITRES // 2
            f_zone = dict(f_mots, d_max=dc, **({} if cc['defaut'] else {'_centre': cc['vecteur']}))
            mots_zone, mots_partout = ([self.par_mots(x, max(c2, k), f) for x in dem['textes']] for f in (f_zone, f_mots))
            zone, partout = ([ls[j][:c2] + [x[2] for x in m[j][:c2]] if j < len(m) else ls[j] for j in range(len(ls))]
                             for ls, m in ((zone, mots_zone), (partout, mots_partout)))
        if couvre and rm:
            seuls = self.titres_un_mot([l for ls in partout[:len(dem['textes'])] for l in ls])
            partout = [[l for l in ls if l not in seuls] for ls in partout]
        couverts, ailleurs = (self.couvertures(dem['textes'], ls) if couvre else [] for ls in (zone, partout))
        art = [[x for x in liste if (x[1], x[2]) != soi][:k] for liste, (_, soi) in zip(art, elements)]
        meilleurs = [round(l[0][0], 4) if l else None for l in art]   # par le sens, que les mots servent ou non
        voies = {}
        if par_les_mots:
            for j, l in enumerate(mots_zone):
                art[j], voies[j] = self.deux_voies(art[j], l[:k], k, Z[j:j + 1])
        fiches = self.mettre_en_forme([[liste] for liste in art], False, {})
        for j, v in voies.items():
            fiches[j] = self.dire_voies(fiches[j], v)
        sortie = []
        for j, ((el, soi), liste) in enumerate(zip(elements, proches)):
            voisins = [x for x in liste[0] if (x[1], x[2]) != soi][:N]
            h, par_cat, par_theme = np.zeros(256, np.int64), np.zeros(8, np.int64), {}
            for nom in {x[1] for x in voisins}:
                L = np.array(sorted(x[2] for x in voisins if x[1] == nom), dtype=np.int64)
                c = self.couches[nom]
                h += np.bincount(np.asarray(c.mm['an'][L]), minlength=256)
                par_cat += np.bincount(np.asarray(c.mm['cat'][L]) & 7, minlength=8)
                for th in np.asarray(c.mm['theme'][L]).tolist():
                    if th:
                        par_theme[th] = par_theme.get(th, 0) + 1
            debut = an_courant - 14
            annees = {'avant_%d' % debut: int(h[1:max(1, debut - 1870)].sum())}
            annees.update({str(1870 + a): int(h[a]) for a in range(max(1, debut - 1870), 256) if h[a]})
            annees['inconnue'] = int(h[0])
            if soi is None or soi[0] not in couches:
                dans_zone = False
            elif cc['defaut'] or self.index is None:
                dans_zone = self.couches[soi[0]].mm['d'][soi[1]] <= math.floor(dc * 65535)
            else:                                               # zone d'un autre centre : même règle que zone_centre
                dans_zone = float(cosinus(pour_couche(Z, 'oa')[j:j + 1].float(), cc['vecteur'])[0]) >= self.index.sim_de_d(dc)
            el.update({
                'art_anterieur': fiches[j],
                'presence': {'d_centre': dc, 'seuil': seuil, 'meilleur_centre': meilleurs[j],
                             'au_dessus_du_seuil': int(nb[j]) - int(bool(dans_zone)) if seuil is not None else None,
                             'meilleur_toutes_zones': round(voisins[0][0], 4) if voisins else None},
                'actualite': {'n': len(voisins), 'par_annee': annees, 'annees_recentes': '%d à %d' % (an_courant - 2, an_courant),
                              'part_recente': self.part_recente(h, an_courant), 'part_recente_couche': self.part_recente(h_couche, an_courant)},
                'voisinage': {'par_constellation': {CLES[g]: int(par_cat[g]) for g in range(8)},
                              'themes': [{'theme': self.themes[th], 'n': n} for th, n in sorted(par_theme.items(), key=lambda x: (-x[1], x[0]))[:10]]}})
            if j < len(couverts) and couverts[j]:               # les textes viennent en premier
                el['couverture'] = c = couverts[j]
                rien = Z.ndim == 3 and (meilleurs[j] is None or meilleurs[j] < SEUIL_PRESENCE['adaptee'])   # échelle de la requête adaptée seulement
                c['voies'], c['seuil_connue'] = chemin, COUVERTURE_CONNUE[chemin]
                c['etat'] = 'connue' if c['part'] >= c['seuil_connue'] else 'peut-être neuve' if rien and c['part'] < COUVERTURE_NEUVE else 'indécis'
                c['lecture'] = LECTURE_COUVERTURE[c['etat']] % (() if c['etat'] != 'connue' else round(100 * c['seuil_connue']))
                a = ailleurs[j]                                 # un titre hors de la zone en dit plus que ceux de la zone
                if a and a['part'] >= c['seuil_connue'] and a['part'] > c['part']:
                    el['couverture_ailleurs'] = dict(a, lecture='hors de la zone du centre : la même idée dans un autre domaine, ou la moitié seulement ; lire ce titre')
            sortie.append(el)
        for nom in lues[1:]:
            a_part = self.mesurer_a_part(nom, Z, [soi for _, soi in elements], min(k, AUTRES_K), dc, None if cc['defaut'] else cc['vecteur'])
            for el, x in zip(sortie, a_part):
                el.setdefault('autres_couches', {})[nom] = x
        dit = self.dire_requete(dem, lues, Z) if dem.get('textes') else {'lecture': LECTURE + (LECTURE_AUTRES if lues[1:] else '')}
        return {'couches': lues, 'centre': cc['nom'], 'mesures': sortie, **dit,
                'lecture': dit['lecture'] + ' part_recente : parmi les années connues des N plus proches.'
                + ('' if cc['defaut'] else ' Autre centre : zone du centre = points dont la distance estimée à ce centre (étalon '
                   'ressemblance -> d appris sur le centre de la carte) est ≤ d_centre.')}

    def mesurer_a_part(self, nom, Z, sois, k, dc, centre):
        """mesurer, une couche autre que la principale : ses k textes les plus proches dans la zone du centre, avec ses scores et
        son seuil. Rien d'ici n'entre dans l'art antérieur, la présence, la couverture ni l'actualité de la couche principale :
        une moisson ne fait jamais dire « connue » ni « peut-être neuve ». Le seuil est celui d'une idée écrite : pour un point
        (sois[j] non nul), rien n'est compté."""
        seuil = SEUIL_PRESENCE.get(nom)
        zone, nb = self.chercher_centre(Z, [nom], k + 1, dc, seuil, centre)
        partout = self.chercher_codes(Z, [nom], 2, False, {})
        zone, partout = ([[x for x in l if (x[1], x[2]) != soi] for l, soi in zip(ls, sois)] for ls in (zone, [g[0] for g in partout]))
        fiches = self.mettre_en_forme([[l[:k]] for l in zone], False, {})
        sortie = []
        for soi, f, z, p, n in zip(sois, fiches, zone, partout, nb):
            compte = seuil is not None and soi is None
            sortie.append({'art_anterieur': f, 'presence': {
                'd_centre': dc, 'seuil': seuil if compte else None, 'meilleur_centre': round(z[0][0], 4) if z else None,
                'au_dessus_du_seuil': int(n) if compte else None, 'meilleur_toutes_zones': round(p[0][0], 4) if p else None}})
        return sortie

    def titres_un_mot(self, lignes):
        """Celles de ces lignes de oa dont le titre n'a qu'un mot (« Preface », « Hours ») ou aucun, hors écritures sans
        espaces : trop peu pour dire une idée."""
        if self.index is None or self.index.fiches is None or not lignes:
            return set()
        import liens
        titres = {l: f['titre'] or '' for l, f in self.index.fiches.lire(np.unique(np.array(lignes, np.int64))).items()}
        return {l for l, t in titres.items() if len(re.findall(r'[^\W_]+', re.sub('<[^<>]*>', ' ', t))) < 2 and not liens.SANS_ESPACES.search(t)}

    def couvertures(self, textes, lignes):
        """Pour chaque idée, le titre proche (lignes oa, les plus proches d'abord) qui porte la plus grande part de ses mots,
        pesés par leur rareté. Mesuré le 22/12/2026 (_revue/_deux_voies.py, _trois_etats.py), zone du centre, sur 100 idées
        connues, 100 neuves, 100 dures, 50 titres par le sens et 50 par les mots, seuil 60 % : « connue » 96, 2, 3 ;
        « peut-être neuve » 0, 59, 65 ; le reste est indécis. Par le sens seul, seuil 45 % : 89, 3, 2 et 2, 78, 73. Lue sur
        toute la carte, la règle appellerait « connue » 18 neuves et 52 dures (le titre de biologie dont l'idée s'inspire) :
        d'où la zone, et le titre d'ailleurs dit à part. Une idée connue dite avec d'autres mots que ses auteurs est
        rarement « connue » : sur 17 phrases de chasseurs dont une publication proche est sur la carte, 1 « connue »,
        14 indécises, 2 « peut-être neuve ». Une publication hors de la zone échappe à la règle : sur 220 reformulations
        de publications d'autres domaines, 180 « peut-être neuve ».
        Ces taux ne valent que pour des idées courtes : voir LECTURE_COUVERTURE."""
        fi = self.index.fiches.lire(np.unique(np.concatenate([np.array(l, np.int64) for l in lignes] + [np.zeros(0, np.int64)])))
        sortie = []
        for texte, l in zip(textes, lignes):
            l = list(dict.fromkeys(l))
            c = self.mots().couverture(texte, [fi[x]['titre'] or '' for x in l]) if l else None
            if not c:                                           # aucun titre, ou aucun mot porteur dans l'idée
                sortie.append(None)
                continue
            j = int(np.argmax(c))
            sortie.append({'part': round(c[j], 3), 'id': 'W%d' % int(self.couches['oa'].mm['id'][l[j]]), 'titre': fi[l[j]]['titre'],
                           'titres_lus': len(l)})
        return sortie

    # ------------------------------------------------ chaînes A – B – C : le pont le plus solide entre deux sens
    def chaines(self, bouts, cites_min, h_max=6, tol=0.02, M=48, G=7, exact=False, richesse_min=None):
        """bouts : [(za, zb, exclure)] vecteurs réduits normalisés (numpy) et points à écarter. Pour chaque paire, la chaîne
        de publications réelles A → … → B dont le maillon le plus faible est le plus fort possible, en au plus h_max
        maillons ; parmi les chaînes à moins de tol de la meilleure, la plus courte ; à longueur et maillon faible égaux,
        la plus forte en somme. Viviers : les M plus proches de A, de B et de G points répartis sur l'arc A → B.
        za, zb : (D,), ou (2, D) pour un texte lu en requête adaptée (pour_couche) : un arc par version ; A – B directement
        se mesure dans l'espace de oa, sauf si un des bouts est un point d'une autre couche."""
        torch = self.torch
        couches = [c for c in COUCHES_PREUVE if c in self.couches][:1]   # une chaîne compare ses maillons : une seule échelle
        versions = 2 if any(z.ndim == 2 for za, zb, _ in bouts for z in (za, zb)) else 1
        bouts = [tuple(np.broadcast_to(z, (versions, z.shape[-1])) for z in (za, zb)) + (exclure,) for za, zb, exclure in bouts]
        Zs = []
        for A2, B2, _ in bouts:
            arcs = []
            for za, zb in zip(A2, B2):
                th = math.acos(float(np.clip(cosinus(za, zb), -1, 1)))
                gs = [za, zb]
                for j in range(1, G + 1):
                    u = j / (G + 1)
                    g = (math.sin((1 - u) * th) * za + math.sin(u * th) * zb) / math.sin(th) if th > 1e-4 else za
                    gs.append(normer(g))
                arcs.append(gs)
            Zs += [np.stack(x) if versions == 2 else x[0] for x in zip(*arcs)]
        f = {'cites_min': cites_min} if cites_min else {}
        f['exact'] = exact
        if richesse_min:
            f['richesse_min'] = richesse_min
        listes = self.chercher_codes(torch.tensor(np.stack(Zs), dtype=torch.float32, device=self.dev), couches, M, False, f)
        sortie = []
        for b, (A2, B2, exclure) in enumerate(bouts):
            vivier = {(nom, l) for liste in listes[b * (G + 2):(b + 1) * (G + 2)] for _, nom, l in liste[0]} - set(exclure)
            vivier = sorted(vivier, key=lambda x: (x[0], int(self.numeros(*x))))     # par numéro W : l'ordre des lignes ne départage rien
            v = 1 if versions == 2 and any(nom != 'oa' for nom, _ in exclure) else 0
            za, zb = A2[v], B2[v]
            V = [torch.tensor(za, device=self.dev)[None, :].float()]
            if vivier:
                C = np.stack([np.asarray(self.couches[nom].mm['code'][l]) for nom, l in vivier])
                V.append(self.red.decoder(torch, torch.from_numpy(C).to(self.dev), exact=True))
            V.append(torch.tensor(zb, device=self.dev)[None, :].float())
            V = normer(torch.cat(V))
            W = cosinus(V, V.T).cpu().numpy().astype(np.float64)
            n = len(W)
            B = n - 1
            if versions == 2 and vivier:                        # chaque bout, dans la version de la couche de chaque étape
                num = np.array([0 if nom == 'oa' else 1 for nom, _ in vivier])
                P = V[1:B].cpu().numpy().astype(np.float64)
                for i, z in ((0, A2), (B, B2)):
                    z = z / (np.linalg.norm(z, axis=1, keepdims=True) + 1e-12)
                    W[i, 1:B] = W[1:B, i] = (P * z[num]).sum(1).astype(np.float32)
            np.fill_diagonal(W, -np.inf)
            Fh = [W[0].copy()]                                  # Fh[h-1][v] : meilleur maillon faible de A à v en h maillons
            Fh[0][0] = -np.inf
            for h in range(2, h_max + 1):
                avant = Fh[-1].copy()
                avant[B] = -np.inf                              # on ne repart pas de l'arrivée (A – … – B – x – B)
                cand = np.minimum(avant[:, None], W)
                fn = cand.max(0)
                fn[0] = -np.inf
                Fh.append(fn)
            vals = [float(x[B]) for x in Fh]
            meilleur = max(vals)
            h = next(i + 1 for i, v in enumerate(vals) if v >= meilleur - tol)
            beta = vals[h - 1] - 1e-9
            Wb = np.where(W >= beta, W, -np.inf)                # à maillon faible tenu, la plus forte en somme
            g = Wb[0].copy()
            g[0] = -np.inf
            ptr = []
            for _ in range(2, h + 1):
                g[B] = -np.inf                                  # l'arrivée n'est pas une étape
                c = g[:, None] + Wb
                ptr.append(c.argmax(0))
                g = c.max(0)
                g[0] = -np.inf
            chemin, v = [B], B
            for p in reversed(ptr):
                v = int(p[v])
                chemin.append(v)
            chemin.append(0)
            chemin = chemin[::-1]
            forces = [float(W[chemin[i], chemin[i + 1]]) for i in range(len(chemin) - 1)]
            th = math.acos(float(np.clip(cosinus(za, zb), -1, 1)))
            sortie.append({'etapes': [vivier[i - 1] for i in chemin[1:-1]], 'forces': forces, 'directe': float(W[0, B]),
                           'ideale': math.cos(th / max(1, h)), 'vivier': len(vivier), 'par_longueur': [round(x, 4) for x in vals]})
        return sortie

    def liens_groupes(self, p1, p2):
        """Ce que le graphe dit du passage d'une publication à l'autre (groupes, liens point à point)."""
        ix = self.index
        if ix is None or p1 is None or p2 is None or p1[0] != 'oa' or p2[0] != 'oa':
            return None
        g1, g2 = (int(x) for x in ix.groupe_de([p1[1], p2[1]]))
        if g1 == g2:
            return {'groupes': ['G%d' % g1, 'G%d' % g2], 'meme_groupe': True}
        r = {'groupes': ['G%d' % g1, 'G%d' % g2], 'meme_groupe': False}
        j = np.flatnonzero(ix.gv[g1] == g2)
        if len(j):
            r['ressemblance_centres'] = round(float(ix.gs[g1, j[0]]), 4)
            if ix.graphe is not None:
                r['liens_point_a_point'] = int(ix.gl[g1, j[0]])
        else:
            r['groupes_voisins'] = False                        # hors des SONDES groupes les plus proches : aucun lien du graphe v1
        if ix.graphe is not None and getattr(ix.graphe, 'version', 1) != 1:
            r['liens_comptes_sur'] = 'graphe version 1 (le graphe lu est la version %d, qui relie aussi des groupes plus ' \
                                     'lointains : ces nombres ne sont pas les siens)' % ix.graphe.version
        return r

    def rendre_chaine(self, ch, bout_a, bout_b, fiches):
        etapes = [{'role': 'depart', 'type': bout_a['type'], 'id': bout_a.get('id'), 'nom': bout_a['nom'],
                   **({k: bout_a[k] for k in ('d', 'direction') if bout_a.get(k) is not None}),
                   **({'fiche': bout_a['fiche']} if bout_a.get('fiche') else {})}]
        for p in ch['etapes']:
            fi = self.publique(fiches[p])
            del fi['score']
            etapes.append(dict(fi, role='etape'))
        etapes.append({'role': 'arrivee', 'type': bout_b['type'], 'id': bout_b.get('id'), 'nom': bout_b['nom'],
                       **({k: bout_b[k] for k in ('d', 'direction') if bout_b.get(k) is not None}),
                       **({'fiche': bout_b['fiche']} if bout_b.get('fiche') else {})})
        points = [bout_a.get('soi')] + list(ch['etapes']) + [bout_b.get('soi')]
        maillons = []
        for i, fo in enumerate(ch['forces']):
            m = {'de': etapes[i].get('id') or etapes[i]['nom'][:60], 'vers': etapes[i + 1].get('id') or etapes[i + 1]['nom'][:60],
                 'force': round(fo, 4)}
            lg = self.liens_groupes(points[i], points[i + 1])
            if lg:
                m['graphe'] = lg
            maillons.append(m)
        i = int(np.argmin(ch['forces']))
        return {'etapes': etapes, 'maillons': maillons,
                'maillon_faible': {'rang': i, 'force': round(ch['forces'][i], 4), 'de': maillons[i]['de'], 'vers': maillons[i]['vers']},
                'force_directe': round(ch['directe'], 4), 'force_ideale': round(ch['ideale'], 4),
                'meilleur_maillon_faible_par_longueur': ch['par_longueur'], 'vivier': ch['vivier']}

    def cmd_chemin(self, dem, t):
        cc = self.centre_choisi(dem)
        forme = dem.get('requete') or FORMES_REQUETE[0]
        a = self.resoudre_bout(dem['depart'], cc, forme)
        b = self.resoudre_bout(dem['arrivee'], cc, forme)
        t['lecture_s'] = time.time()
        cites = dem.get('cites_min', CITES_PISTE)
        riche = self.richesse_defaut(dem)
        exclure = [x['soi'] for x in (a, b) if x.get('soi')]
        ch = self.chaines([(a['z'], b['z'], exclure)], cites, h_max=dem.get('etapes_max', 6), exact=dem.get('exact'),
                          richesse_min=riche)[0]
        t['recherche_s'] = time.time()
        fiches = self.fiches(set(ch['etapes']))
        r = self.rendre_chaine(ch, a, b, fiches)
        texte = [x['z'][None] for x in (a, b) if x['type'] == 'texte']
        dit = self.dire_requete(dem, ['oa'], max(texte, key=lambda z: z.ndim)) if texte else {'lecture': LECTURE}
        return {'chemin': r, 'centre': cc['nom'], **dit, 'parametres': {'cites_min': cites, 'etapes_max': dem.get('etapes_max', 6),
                                                                 'richesse_min': riche},
                'lecture': dit['lecture'] + ' Chaîne : chaque étape est une publication réelle (citations ≥ cites_min) ; force d\'un maillon = '
                           'ressemblance des deux codes. Le maillon faible est l\'endroit où personne n\'a encore fait le lien (ou où les '
                           'couches lues n\'en gardent pas trace). force_ideale = cos(angle A–B / nombre de maillons) : la force qu\'aurait '
                           'chaque maillon si des publications jalonnaient régulièrement l\'arc A → B ; un maillon faible très en dessous '
                           'signale un vide. graphe : groupes des deux publications et nombre de liens point à point (graphe des '
                           'voisins) entre ces groupes. meilleur_maillon_faible_par_longueur : pour chaque nombre de maillons, un plafond '
                           '(une étape peut y revenir sur ses pas, jamais par l\'arrivée) ; seule la chaîne rendue est exacte.'}

    # ------------------------------------------------ ponts : candidats lointains, pont déjà fait, chaîne vers le problème
    def cmd_ponts(self, dem, t):
        torch = self.torch
        couches = self.couches_preuve(dem)
        if dem.get('couche') and len(couches) > 1:
            raise ValueError('ponts : une seule couche à la fois (les scores de deux couches ne se comparent pas)')
        couches = couches[:1]                                   # sans --couche : la première couche de preuve codée (oa)
        cc = self.centre_choisi(dem)
        f = {x: dem[x] for x in ('cat', 'annee_min', 'annee_max', 'exact', 'd_max') if dem.get(x) is not None}
        f['d_min'] = 0.5 if dem.get('d_min') is None else dem['d_min']
        f['cites_min'] = CITES_PISTE if dem.get('cites_min') is None else dem['cites_min']
        riche = self.richesse_defaut(dem)
        if riche:
            f['richesse_min'] = riche
        if not cc['defaut']:
            f['_centre'] = cc['vecteur']
        k = dem['k']
        problemes = dem['textes']
        mecas = dem.get('mecanismes') or []
        Z = normer(self.lire_requetes(problemes + mecas, dem.get('requete') if 'oa' in couches else 'grand'))
        Zp, Zm = Z[:len(problemes)], Z[len(problemes):]
        t['lecture_s'] = time.time()
        requetes = Zm if len(mecas) else Zp                     # 1. candidats : par les mécanismes, sinon par le problème
        listes = self.chercher_codes(requetes, couches, k, True, f)
        par_prob = []
        for p in range(len(problemes)):
            vus = {}
            for q, groupes in enumerate(listes):
                if not len(mecas) and q != p:
                    continue
                for liste in groupes:
                    for s, nom, l in liste:
                        if (nom, l) not in vus or s > vus[(nom, l)][0]:
                            vus[(nom, l)] = (s, q)
            par_prob.append(vus)
        ponts, chaines = [], []                                 # 2. pont déjà fait : ressemble au candidat ET au problème
        # le pont est cherché dans TOUT le corpus, sans cites_min : une publication récente, encore peu citée, qui relie
        # déjà le candidat au problème ferme le trou (relecture du 21/12/2026 : avant, citées ≥ 5 seulement, 19,7 % du corpus)
        fp = {'exact': f.get('exact'), 'richesse_min': riche}
        for p, vus in enumerate(par_prob):
            cands = sorted(vus)
            pont = {}
            if cands:
                Zc = torch.cat([self.vecteur_point(nom, l) for nom, l in cands]).float()
                res = self.chercher_codes(Zc, couches, 3, False, fp, aussi=Zp[p:p + 1])
                for cand, liste in zip(cands, res):
                    autre = [x for x in liste[0] if (x[1], x[2]) != cand]
                    pont[cand] = autre[0] if autre else None
            ponts.append(pont)
        fiches = self.fiches({c for vus in par_prob for c in vus} | {(x[1], x[2]) for pont in ponts for x in pont.values() if x})
        sortie, a_chainer = [], []
        for p, (texte, vus, pont) in enumerate(zip(problemes, par_prob, ponts)):
            zps = {nom: pour_couche(Zp[p:p + 1], nom)[0].cpu().numpy() for nom in couches}   # le problème, vu par chaque couche
            items = []
            for (nom, l), (s, q) in vus.items():
                fi = fiches[(nom, l)]
                if f['cites_min'] and nom == 'oa' and (fi['citations'] or 0) < f['cites_min']:
                    continue
                zc = normer(self.vecteur_point(nom, l))[0].cpu().numpy()
                cos = float(np.clip(cosinus(zc, zps[nom]), -1, 1))
                ideal = math.sqrt((1 + cos) / 2)
                r = self.publique(fi)
                del r['score']
                r['ressemblance'] = round(s, 4)
                if len(mecas):
                    r['mecanisme'] = q
                r['ressemblance_probleme'] = round(cos, 4)
                b = pont.get((nom, l))
                if b:
                    zb = normer(self.vecteur_point(b[1], b[2]))[0].cpu().numpy()
                    fb = self.publique(fiches[(b[1], b[2])])
                    r['pont'] = {'id': fb['id'], 'titre': fb['titre'], 'annee': fb['annee'], 'citations': fb['citations'],
                                 'constellation': fb['constellation'], 'd': fb['d'], 'direction': fb['direction'],
                                 'ressemblance_candidat': round(float(cosinus(zb, zc)), 4), 'ressemblance_probleme': round(float(cosinus(zb, zps[b[1]])), 4),
                                 'force': round(b[0], 4)}
                    pf = b[0]
                else:
                    r['pont'] = None
                    pf = 0.0
                r['pont_ideal'] = round(ideal, 4)
                r['trou'] = round(max(0.0, 1 - pf / ideal), 4)
                r['score'] = round(s * r['trou'], 4)
                r['_cle'] = (nom, l)
                items.append(r)
            items.sort(key=lambda r: -r['score'])
            for r in items[:dem.get('chaines', 3)]:
                a_chainer.append((p, r))
            gardees = f.get('cat') or CLES
            sortie.append({'probleme': texte[:200], 'mecanismes': [x[:200] for x in mecas], 'candidats': items,
                           'par_constellation': {c: [r['id'] for r in items if r['constellation'] == c] for c in CLES if c in gardees}})
        if a_chainer:                                           # 3. chaîne de chaque meilleur candidat vers le problème
            zs = [(normer(self.vecteur_point(*r['_cle']))[0].cpu().numpy(), Zp[p].cpu().numpy(), [r['_cle']])
                  for p, r in a_chainer]
            chs = self.chaines(zs, f['cites_min'], h_max=6, exact=f.get('exact'), richesse_min=riche)
            fi2 = self.fiches({e for ch in chs for e in ch['etapes']})
            for (p, r), ch in zip(a_chainer, chs):
                bout_a = {'type': 'point', 'id': r['id'], 'nom': r['titre'] or r['id'], 'soi': r['_cle'], 'd': r['d'], 'direction': r['direction']}
                bout_b = {'type': 'texte', 'nom': problemes[p][:200], 'soi': None}
                r['chaine'] = self.rendre_chaine(ch, bout_a, bout_b, fi2)
        t['recherche_s'] = time.time()
        for s in sortie:
            for r in s['candidats']:
                r.pop('_cle', None)
        dit = self.dire_requete(dem, couches, Z)
        return {'couches': couches, 'centre': cc['nom'],
                'parametres': {'d_min': f['d_min'], **({'d_max': f['d_max']} if 'd_max' in f else {}), 'k': k,
                               'cites_min': f['cites_min'], 'annee_min': f.get('annee_min'),
                               'chaines': dem.get('chaines', 3), 'richesse_min': riche},
                'requetes': sortie, **dit,
                'lecture': dit['lecture'] + ' Candidats : les k plus proches (des mécanismes s\'il y en a, sinon du problème) dans chaque '
                           'constellation, à d ≥ d_min du centre, citations ≥ cites_min, titre portant au moins richesse_min bits '
                           'd\'information (un titre vide ressemble à tout ; 0 lève le filtre ; candidats, ponts et étapes). '
                           'pont = la publication qui ressemble le plus à '
                           'la fois au candidat et au problème (force = la plus faible des deux ressemblances), cherchée dans tout le '
                           'corpus quelles que soient ses citations (cites_min ne vaut que pour les candidats et les étapes des chaînes ; '
                           'richesse_min vaut aussi pour le pont). pont_ideal = √((1 + cos)/2), '
                           'la force d\'une publication posée exactement à mi-chemin. trou = 1 − pont/pont_ideal : 0 = le lien est déjà '
                           'fait par une publication, grand = personne entre les deux. score = ressemblance × trou : élevé = proche du '
                           'mécanisme ET sans intermédiaire publié. Un trou peut aussi venir d\'un mélange absurde (rien à relier) : '
                           'lire le candidat, le pont et la chaîne avant de conclure.'}

    def repondre(self, dem, relire=True):
        """La réponse à une demande validée. relire=False : sans la seconde moitié de « chercher --relire », que l'appelant
        fait ensuite lui-même (service : hors du verrou des recherches)."""
        demande, t = dem, {'debut': time.time()}
        self._centre_req = None
        self._richesse_appels, self._recherche_appels = [], []
        if dem.get('richesse_min') is None and dem['commande'] in RICHESSE_ACTIVE and self.richesse_lisible():
            dem = dict(dem, richesse_min=RICHESSE_PISTE)          # actif par défaut quand on part d'un texte
        try:
            if self.edition:
                self.edition.recommencer(self)
            if dem.get('centre') and dem['commande'] != 'centre':      # autre centre : chaque fiche porte aussi sa distance à ce centre
                cc = self.centre_choisi(dem)
                if not cc['defaut'] and self.index is not None:
                    self._centre_req = cc['vecteur']
            r = getattr(self, 'cmd_' + dem['commande'])(dem, t)
        except portable.LectureImpossible as e:                  # une panne de lecture : ni réponse, ni preuve
            raise ValueError(json.loads(str(e))['erreur']) from None
        fin = time.time()
        durees = {'total_s': round(fin - t['debut'], 3)}
        if 'lecture_s' in t:
            durees['lecture_s'] = round(t['lecture_s'] - t['debut'], 3)
        if 'recherche_s' in t:
            durees['recherche_s'] = round(t['recherche_s'] - t.get('lecture_s', t['debut']), 3)
            durees['fiches_s'] = round(fin - t['recherche_s'], 3)
        if dem.get('champs'):                                   # lecteur qui paie au mot : seulement les champs demandés
            r = elaguer(r, set(dem['champs']) | {'id'} | ({'titre'} if dem.get('relire') else set()))
            if not dem.get('avec_lecture'):
                r.pop('lecture', None)
        sortie = {'commande': dem['commande']}
        sortie.update(r)
        if dem['commande'] in RICHESSE_ACTIVE or dem.get('richesse_min'):
            # le filtre a-t-il joué ? écartes = publications qui seraient entrées dans la réponse sans lui (première
            # recherche de la commande : les candidats) ; ecartes_total = sur toutes ses recherches (ponts, chaînes)
            rm = dem.get('richesse_min') or None
            if not self.richesse_lisible():
                sortie['filtre_richesse'] = {'actif': False, 'raison': 'richesse des titres pas calculée (liens --etapes richesse)'}
            else:
                ap = self._richesse_appels
                sortie['filtre_richesse'] = {'actif': bool(rm), 'seuil_bits': rm,
                                             'gardes_si_cites_au_moins': RICHESSE_GARDE_CITES if rm else None,
                                             'ecartes': sum(ap[0]) if ap else 0, 'ecartes_total': sum(sum(x) for x in ap)}
        if self._recherche_appels:
            sortie['recherche'] = resume_recherche(self._recherche_appels)
        sortie['durees'] = durees
        if self.edition:
            self.edition.signer(demande, sortie)
        return self.relire(demande, sortie) if relire else sortie


def resume_recherche(appels):
    """Champ « recherche » d'une réponse : par quelle voie les publications (oa) ont été lues, et si la lecture est
    complète. complet = chaque requête a soit tout balayé, soit lu dans ses groupes au moins 90 % (PART_CIBLE) de la cible de points
    qui passent TOUS ses filtres (le régime où le rappel de l'index a été mesuré, ~0,97) ; c'est vrai par construction (par_index
    élargit la sonde puis balaie tout), le champ le dit pour qu'un lecteur n'ait pas à le croire."""
    voies = sorted({a['voie'] for a in appels})
    r = {'voie': ' et '.join(voies), 'complet': True, 'recherches': len(appels)}
    ix = [a for a in appels if a['voie'] == 'index']
    if ix:
        r['sonde_elargie'] = max(a['sonde_elargie'] for a in ix)
        mins = [a['eligibles_lus_min'] for a in ix if a['eligibles_lus_min'] is not None]
        if mins:
            r['eligibles_lus_min'] = min(mins)
    raisons = sorted({a['raison'] for a in appels if a.get('raison')})
    if raisons:
        r['raison_balayage'] = ' ; '.join(raisons)
    return r


CHAMPS_FICHE = ['id', 'couche', 'titre', 'annee', 'citations', 'exemplaires', 'd', 'd_centre', 'direction', 'constellation',
                'theme', 'groupe', 'score', 'ressemblance', 'ressemblance_probleme', 'pont', 'pont_ideal', 'trou', 'mecanisme', 'chaine',
                'role', 'type', 'nom', 'fiche', 'richesse', 'force', 'ressemblance_candidat', 'lettre_a_lettre', 'voie', 'part_mots', 'source']


def elaguer(objet, champs):
    """Dans toute la réponse, chaque fiche ne garde que les champs demandés. Fiche = objet portant « id » et l'un de
    « couche » (publication rendue), « titre » (le pont de ponts), « role » (un bout ou une étape de chaîne) ; la fiche
    imbriquée d'un bout (« fiche ») est gardée et élaguée elle-même."""
    if isinstance(objet, list):
        return [elaguer(x, champs) for x in objet]
    if isinstance(objet, dict):
        fiche = 'id' in objet and ('couche' in objet or 'titre' in objet or 'role' in objet)
        return {k: elaguer(v, champs) for k, v in objet.items() if not fiche or k in champs or k == 'fiche'}
    return objet


# ---------------------------------------------------------------- demandes : contrôle, service, ligne de commande
def valider(dem):
    """Demande (dictionnaire venu du réseau ou de la ligne de commande) -> demande propre, ou ValueError."""
    if not isinstance(dem, dict):
        raise ValueError('la demande doit être un objet JSON')
    permis = {'commande', 'textes', 'k', 'par', 'cat', 'd_min', 'd_max', 'annee_min', 'annee_max', 'cites_min', 'couche',
              'id', 'cellule', 'direction', 'angle', 'ids', 'd_centre', 'seuil', 'n', 'exact', 'centre', 'depart', 'arrivee',
              'mecanismes', 'chaines', 'etapes_max', 'champs', 'avec_lecture', 'graphe', 'richesse_min', 'requete', 'mots', 'relire', 'preuve'}
    inconnus = set(dem) - permis
    if inconnus:
        raise ValueError('champs inconnus : %s' % ', '.join(sorted(map(str, inconnus))[:10]))
    cmd = dem.get('commande')
    if cmd not in REQUETES:
        raise ValueError('commande parmi : %s' % ', '.join(REQUETES))
    p = {'commande': cmd}

    def nombre(cle, bas, haut, entier=False):
        v = dem.get(cle)
        if v is None:
            return
        if isinstance(v, bool) or not isinstance(v, (int, float)) or (entier and not float(v).is_integer()) or not (bas <= v <= haut):
            raise ValueError('%s : nombre%s entre %s et %s' % (cle, ' entier' if entier else '', bas, haut))
        p[cle] = int(v) if entier else float(v)
    textes = dem.get('textes')
    if textes is not None:
        if not isinstance(textes, list) or not 1 <= len(textes) <= BORNES['textes'] or not all(isinstance(x, str) and x.strip() for x in textes):
            raise ValueError('textes : liste de 1 à %d textes non vides' % BORNES['textes'])
        if any(len(x) > BORNES['longueur'] for x in textes):
            raise ValueError('textes : %d caractères au plus chacun' % BORNES['longueur'])
        p['textes'] = textes
    nombre('k', 1, BORNES['k'], True)
    p.setdefault('k', 10 if cmd in ('groupe', 'mesurer', 'ponts', 'titre') else 20)   # mêmes défauts que la ligne de commande
    if dem.get('par') not in (None, 'cat'):
        raise ValueError('par : seulement « cat »')
    p['par'] = dem.get('par')
    for cle, choix in (('cat', CLES), ('couche', COUCHES)):
        v = dem.get(cle)
        if v is not None:
            if not isinstance(v, list) or not v or not all(x in choix for x in v):
                raise ValueError('%s : liste parmi %s' % (cle, ', '.join(choix)))
            p[cle] = list(dict.fromkeys(v))
    nombre('d_min', 0, 1)
    nombre('d_max', 0, 1)
    nombre('annee_min', 0, 3000, True)
    nombre('annee_max', 0, 3000, True)
    nombre('cites_min', 0, 1e9, True)
    nombre('richesse_min', 0, 127)
    if dem.get('requete') is not None:
        if dem['requete'] not in FORMES_REQUETE:
            raise ValueError('requete : %s' % ' ou '.join(FORMES_REQUETE))
        p['requete'] = dem['requete']
    nombre('cellule', 0, 2 ** 31 - 1, True)
    nombre('angle', 0.1, 90)
    p.setdefault('angle', 10.0)
    if dem.get('id') is not None:
        if not isinstance(dem['id'], str) or not re.fullmatch(r'[WSMGwsmg]?\d{1,19}', dem['id'].strip()):
            raise ValueError('id : W123, S12, M345 ou G7')
        p['id'] = dem['id'].strip()
    for cle in ('exact', 'graphe', 'mots'):
        if dem.get(cle) is not None:
            if not isinstance(dem[cle], bool):
                raise ValueError('%s : vrai ou faux' % cle)
            p[cle] = dem[cle]
    nombre('relire', 2, RELIRE_MAX, True)
    if 'relire' in p:
        if cmd != 'chercher' or p['par'] or p.get('mots') is False:
            raise ValueError('relire : seulement avec chercher, sans « par » ni « sans-mots »')
        if p['relire'] < p['k'] or p['relire'] * len(p.get('textes') or []) > RELIRE_MAX:
            raise ValueError('relire : au moins k (%d), et %d titres au plus pour l\'ensemble des textes' % (p['k'], RELIRE_MAX))
        p['mots'] = True
    for cle in ('centre', 'depart', 'arrivee'):
        v = dem.get(cle)
        if v is not None:
            if not isinstance(v, str) or not v.strip() or len(v) > BORNES['longueur']:
                raise ValueError('%s : un texte (≤ %d caractères), un identifiant W/S/M/G, ou « centre »' % (cle, BORNES['longueur']))
            p[cle] = v.strip()
    if dem.get('mecanismes') is not None:
        v = dem['mecanismes']
        if not isinstance(v, list) or not 1 <= len(v) <= 8 or not all(isinstance(x, str) and x.strip() and len(x) <= BORNES['longueur'] for x in v):
            raise ValueError('mecanismes : liste de 1 à 8 textes')
        p['mecanismes'] = v
    if dem.get('champs') is not None:
        v = dem['champs']
        if not isinstance(v, list) or not v or not all(x in CHAMPS_FICHE for x in v):
            raise ValueError('champs : liste parmi %s' % ', '.join(CHAMPS_FICHE))
        p['champs'] = v
    for cle in ('avec_lecture', 'preuve'):                      # preuve : sur une édition portable, elle porte aussi les nombres des textes
        if dem.get(cle) is not None:
            p[cle] = bool(dem[cle])
    nombre('chaines', 0, 10, True)
    nombre('etapes_max', 2, 8, True)
    if dem.get('direction') is not None:
        v = dem['direction']
        if not isinstance(v, list) or len(v) != 3 or not all(isinstance(x, (int, float)) and not isinstance(x, bool) and abs(x) <= 1e6 for x in v) \
                or not any(v):
            raise ValueError('direction : trois nombres, pas tous nuls')
        p['direction'] = [float(x) for x in v]
    nombre('d_centre', 0, 1)
    nombre('seuil', -1, 1)
    nombre('n', 1, 10000, True)
    if dem.get('ids') is not None:
        v = dem['ids']
        if not isinstance(v, list) or not v or not all(isinstance(x, str) and re.fullmatch(r'[WSMwsm]?\d{1,19}', x.strip()) for x in v):
            raise ValueError('ids : liste d\'identifiants W123, S12 ou M345')
        p['ids'] = [x.strip() for x in v]
    if cmd == 'mesurer':
        nb = len(p.get('textes') or []) + len(p.get('ids') or [])
        if not 1 <= nb <= 16:
            raise ValueError('mesurer : de 1 à 16 éléments (textes ou identifiants)')
        if p['k'] > 50:
            raise ValueError('mesurer : k ≤ 50')
    if cmd == 'ponts':
        if 'textes' not in p or len(p['textes']) > 8:
            raise ValueError('ponts : de 1 à 8 problèmes')
        if max(len(p['textes']), len(p.get('mecanismes') or [])) * len(p.get('cat') or CLES) * p['k'] > 512:
            raise ValueError('ponts : au plus 512 candidats (problèmes × constellations × k)')
    if cmd in ('situer', 'chercher', 'titre') and 'textes' not in p:
        raise ValueError('%s : au moins un texte' % cmd)
    if cmd == 'titre':
        refus = [x for x in ('par', 'cat', 'd_min', 'd_max', 'annee_min', 'annee_max', 'cites_min', 'richesse_min', 'couche', 'requete') if dem.get(x)]
        if refus:
            raise ValueError('titre : sans filtre (%s) ; seulement textes, k, champs' % ', '.join(refus))
    if cmd in ('voisins', 'point', 'groupe') and 'id' not in p:
        raise ValueError('%s : un identifiant' % cmd)
    if cmd in ('voisins', 'point') and p['id'][:1] in 'Gg':
        raise ValueError('%s : W123, S12 ou M345 (un groupe : commande « groupe »)' % cmd)
    if cmd == 'groupe' and p['id'][:1] not in 'Gg':
        raise ValueError('groupe : un identifiant G123')
    if cmd == 'chemin' and ('depart' not in p or 'arrivee' not in p):
        raise ValueError('chemin : un départ et une arrivée')
    if cmd == 'region' and sum(x in p for x in ('cellule', 'textes', 'direction')) != 1:
        raise ValueError('region : une zone, et une seule : --cellule, un texte, ou --direction')
    total = p['k'] * (8 if p['par'] else 1) * len(p.get('textes') or [1])
    if total > BORNES['resultats']:
        raise ValueError('trop de résultats demandés (%d, au plus %d) : baisser k ou le nombre de textes' % (total, BORNES['resultats']))
    return p


HOTES_PERMIS = ('127.0.0.1', 'localhost', '[::1]')


def servir(a):
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    if service_ouvert(a.port_service):                          # sous Windows, un second service s'ouvrirait sans erreur
        raise SystemExit('un service écoute déjà sur le port %d : l\'arrêter d\'abord' % a.port_service)
    moteur = Moteur(service=True, processeur=a.processeur, budget_go=a.budget_go)
    try:
        moteur.grand()
    except ValueError as e:                                     # pas assez de mémoire pour le modèle de langue
        raise SystemExit(str(e)) from None
    moteur.placeur()
    note('politique mémoire :', json.dumps(moteur.pol, ensure_ascii=False))

    class Reponse(BaseHTTPRequestHandler):
        protocol_version = 'HTTP/1.1'

        def log_message(self, *x):
            pass

        def envoyer(self, code, objet):
            objet = dict(objet, dossier=MOTEUR)                 # la ligne de commande vérifie qu'on parle du même moteur
            try:
                corps = json.dumps(objet, ensure_ascii=False, separators=(',', ':')).encode('utf-8')
            except UnicodeEncodeError:                          # demi-caractère (\ud800) repris d'une demande : en ASCII
                corps = json.dumps(objet, ensure_ascii=True, separators=(',', ':')).encode('utf-8')
            self.send_response(code)
            self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.send_header('Content-Length', str(len(corps)))
            self.end_headers()
            self.wfile.write(corps)

        def do_GET(self):
            self.envoyer(405, {'erreur': 'POST seulement, corps JSON {"commande": …}'})

        def do_POST(self):
            hote = (self.headers.get('Host') or '').strip().lower()
            hote = hote.rsplit(':', 1)[0] if not hote.endswith(']') else hote
            if hote not in HOTES_PERMIS:                        # page web dont le nom est rebranché sur 127.0.0.1
                self.close_connection = True
                return self.envoyer(403, {'erreur': 'hôte %r refusé : 127.0.0.1 ou localhost seulement' % hote[:100]})
            try:
                n = int(self.headers.get('Content-Length') or 0)
            except ValueError:
                n = -1
            if not 0 < n <= BORNES['corps']:
                self.close_connection = True
                return self.envoyer(413, {'erreur': 'corps de 1 octet à %d octets' % BORNES['corps']})
            if not (self.headers.get('Content-Type') or '').startswith('application/json'):
                self.close_connection = True                    # une page web ne peut pas envoyer ce type sans permission
                return self.envoyer(415, {'erreur': 'Content-Type: application/json attendu'})
            corps = self.rfile.read(n)
            try:
                dem = valider(json.loads(corps.decode('utf-8')))
            except (ValueError, UnicodeDecodeError, OverflowError, RecursionError) as e:
                return self.envoyer(400, {'erreur': str(e)[:500] or type(e).__name__})
            try:
                textes = list(dem.get('textes') or []) + list(dem.get('mecanismes') or [])
                textes += [dem[x] for x in ('centre', 'depart', 'arrivee') if dem.get(x)
                           and not re.fullmatch(r'[WSMGwsmg]\d{1,19}|centre|d[eé]faut', dem[x].strip(), re.I)]
                if dem['commande'] in ('point', 'voisins', 'groupe', 'etat', 'titre'):
                    textes = [x for x in textes if x == dem.get('centre')]
                moteur.prelire(textes)                          # hors du verrou : en lot avec les requêtes voisines
                with moteur.verrou:
                    r = moteur.repondre(dem, relire=False)
                r = moteur.relire(dem, r)
                r['via'] = 'service'
                self.envoyer(200, r)
            except ValueError as e:
                self.envoyer(400, {'erreur': str(e)})
            except Exception as e:                              # le service reste debout
                note('erreur :', repr(e))
                self.envoyer(500, {'erreur': repr(e)[:500]})

    class Serveur(ThreadingHTTPServer):
        allow_reuse_address = False                             # sous Windows, SO_REUSEADDR laisse deux services sur un port

    port = a.port_service
    serveur = Serveur(('127.0.0.1', port), Reponse)
    note('moteur prêt : http://127.0.0.1:%d/ (POST JSON) — Ctrl+C pour arrêter' % port)
    try:
        serveur.serve_forever()
    except KeyboardInterrupt:
        pass


def service_ouvert(port):
    import socket
    try:
        with socket.create_connection(('127.0.0.1', port), timeout=0.3):
            return True
    except OSError:
        return False


def demander(dem, port):
    import urllib.error
    import urllib.request
    req = urllib.request.Request('http://127.0.0.1:%d/' % port, data=json.dumps(dem).encode('utf-8'),
                                 headers={'Content-Type': 'application/json'})
    try:
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req, timeout=900) as r:      # cette machine : jamais par le mandataire réglé sur elle
            return json.loads(r.read().decode('utf-8'))
    except urllib.error.HTTPError as e:
        return json.loads(e.read().decode('utf-8'))
    except (urllib.error.URLError, ConnectionError):
        return None


def analyser(argv):
    import argparse
    lu, j = [], 0
    while j < len(argv):                                        # « --direction -1,0.5,2 » : argparse y voit une option
        if argv[j] == '--direction' and j + 1 < len(argv) and argv[j + 1][:1] == '-':
            lu.append('--direction=' + argv[j + 1])
            j += 2
        else:
            lu.append(argv[j])
            j += 1
    argv = lu
    p = argparse.ArgumentParser(prog='moteur.py', description='Moteur de requêtes du cosmos (voir l\'en-tête du fichier).')
    sp = p.add_subparsers(dest='commande', required=True)

    def communs(q):
        q.add_argument('--exact', action='store_true', help='balayage complet (référence) au lieu de l\'index')
        q.add_argument('--centre', help='autre centre : texte, W123, S12, G7 (défaut : le centre de la carte)')
        q.add_argument('--champs', help='champs gardés dans chaque fiche, séparés par des virgules (ex. id,titre,score) ; '
                                        'retire aussi « lecture »')
        q.add_argument('--local', action='store_true', help='calculer ici sans passer par le service')
        q.add_argument('--port', type=int, default=PORT)
        q.add_argument('--processeur', action='store_true', help='sans carte graphique')
        q.add_argument('--budget-go', type=float, help='budget sur la carte graphique, en Go')
        q.add_argument('--preuve', metavar='FICHIER', help='édition portable : écrit la preuve de cette réponse (portable.py rejouer FICHIER) ; chemin pris depuis la racine du dépôt')

    def filtres(q, avec_k=True):
        if avec_k:
            q.add_argument('--k', type=int, default=20)
            q.add_argument('--par', choices=['cat'])
        q.add_argument('--cat', help='constellations gardées, séparées par des virgules : ' + ','.join(CLES))
        q.add_argument('--d-min', type=float)
        q.add_argument('--d-max', type=float)
        q.add_argument('--annee-min', type=int)
        q.add_argument('--annee-max', type=int)
        q.add_argument('--cites-min', type=int)
        q.add_argument('--richesse-min', type=float, help='bits d\'information minimaux du titre (oa ; défaut %g pour chercher, 0 : sans filtre)' % RICHESSE_PISTE)
        q.add_argument('--couche', help='couches, séparées par des virgules : oa,sujets,moissons')

    def forme(q):
        q.add_argument('--requete', choices=FORMES_REQUETE, help='textes lus en requête adaptee (défaut, si « moteur.py adaptateur » '
                                                                  'a été fait) ou grand (vecteur du grand modèle tel quel)')

    def mots(q):
        q.add_argument('--mots', action='store_true', default=None, help='deux voies : une publication par le sens, une par les mots de son titre, à tour de rôle (mesurer : déjà le cas par défaut)')
        q.add_argument('--sans-mots', dest='mots', action='store_false', help='par le sens seul')

    b = sp.add_parser('base')
    b.add_argument('--dim', type=int)
    b.add_argument('--nb-base', type=int, default=300000)
    b.add_argument('--nb-ajust', type=int, default=150000)
    b.add_argument('--processeur', action='store_true')
    b.add_argument('--fils', type=int, default=8)
    c = sp.add_parser('codes')
    c.add_argument('--fichiers', type=int, help='seulement les N premiers fichiers placés (essais)')
    c.add_argument('--preparateurs', type=int, default=6)
    c.add_argument('--couche')
    c.add_argument('--processeur', action='store_true')
    c.add_argument('--fils', type=int, default=8)
    li = sp.add_parser('liens', help='construit index, graphe des voisins, micro-thèmes (reprenable : relancer jusqu\'au bout)')
    li.add_argument('--etapes', help='parmi kmeans,ranger,graphe,couches,mesures (défaut, dans l\'ordre) ; fiches, richesse, titres, mots, manifeste (à part, '
                                     'processeur seul : peuvent tourner à côté) ; latence (service lancé)')
    li.add_argument('--taille', type=int, help='points par groupe visés (nouvelle construction seulement)')
    li.add_argument('--sondes', type=int, help='groupes candidats de l\'auto-jointure (nouvelle construction seulement)')
    li.add_argument('--iterations', type=int, default=16, help='itérations des k-moyennes au plus')
    li.add_argument('--couche', help='étape couches : sujets,moissons')
    li.add_argument('--port', type=int, help='étape latence : port du service (défaut %d)' % PORT)
    li.add_argument('--fils', type=int, default=6, help='étapes fiches, richesse : fils de lecture ; titres : processus')
    li.add_argument('--memoire', type=int, help='mémoire vive au plus, en Mo (Windows) ; sans elle, seules manifeste (3 000) et mesures2 (6 000) sont bornées')
    li.add_argument('--limite', type=int, help='étape graphe2 : super-groupes au plus dans ce passage (essais de durée)')
    ad = sp.add_parser('adaptateur', help='apprend l\'adaptateur de requête de chercher (≈ 6 min, carte graphique)')
    ad.add_argument('--n', type=int, default=200000, help='titres d\'apprentissage (défaut 200 000)')
    ad.add_argument('--processeur', action='store_true')
    s = sp.add_parser('servir')
    s.add_argument('port_service', nargs='?', type=int, default=PORT)
    s.add_argument('--processeur', action='store_true')
    s.add_argument('--budget-go', type=float)
    for nom in ('situer', 'chercher'):
        q = sp.add_parser(nom)
        q.add_argument('textes', nargs='+')
        if nom == 'chercher':
            filtres(q)
            forme(q)
            mots(q)
            q.add_argument('--relire', type=int, metavar='N', help='relit N titres (%d au plus), moitié par le sens, moitié par les mots, avec le modèle '
                                                                   'entier, et rend les k plus proches. %s' % (RELIRE_MAX, RELIRE_MESURE))
        communs(q)
    q = sp.add_parser('titre', help='la publication qui porte exactement ce titre')
    q.add_argument('textes', nargs='+')
    q.add_argument('--k', type=int, default=10)
    communs(q)
    q = sp.add_parser('voisins')
    q.add_argument('id')
    q.add_argument('--graphe', action='store_true', help='lire le graphe précalculé (plus rapide, rappel plus bas : liens.log)')
    filtres(q)
    communs(q)
    q = sp.add_parser('region')
    q.add_argument('textes', nargs='*')
    q.add_argument('--cellule', type=int)
    q.add_argument('--direction')
    q.add_argument('--angle', type=float, default=10.0)
    filtres(q, avec_k=False)
    communs(q)
    q = sp.add_parser('point')
    q.add_argument('id')
    communs(q)
    q = sp.add_parser('etat')
    communs(q)
    q = sp.add_parser('mesurer')
    q.add_argument('elements', nargs='+', help='textes, ou identifiants W123 / S12 / M345')
    q.add_argument('--k', type=int, default=10, help='art antérieur : nombre de points de la zone du centre')
    q.add_argument('--n', type=int, default=2000, help='actualité, voisinage : nombre de plus proches toutes zones')
    q.add_argument('--d-centre', type=float, default=0.35)
    q.add_argument('--seuil', type=float, default=None)      # voir SEUIL_PRESENCE
    q.add_argument('--couche', help='défaut : oa,moissons')
    q.add_argument('--richesse-min', type=float, help='bits d\'information minimaux du titre de l\'art antérieur (défaut %g ; 0 : sans filtre)' % RICHESSE_PISTE)
    forme(q)
    mots(q)
    communs(q)
    q = sp.add_parser('ponts')
    q.add_argument('textes', nargs='+')
    q.add_argument('--k', type=int, default=10, help='candidats par constellation')
    q.add_argument('--d-min', type=float, default=0.5)
    q.add_argument('--d-max', type=float, help='candidats à d ≤ d_max')
    q.add_argument('--d-centre', type=float, default=0.35)
    q.add_argument('--annee-min', type=int)
    q.add_argument('--annee-max', type=int)
    q.add_argument('--cites-min', type=int)
    q.add_argument('--cat')
    q.add_argument('--couche', help='défaut : oa,moissons')
    q.add_argument('--mecanisme', action='append', help='le mécanisme dit sans les mots de l\'énergie (anglais conseillé) ; répétable')
    q.add_argument('--chaines', type=int, help='chaînes vers le problème pour les N meilleurs candidats (défaut 3)')
    q.add_argument('--richesse-min', type=float, help='bits d\'information minimaux du titre (défaut %g ; 0 : sans filtre)' % RICHESSE_PISTE)
    forme(q)
    communs(q)
    q = sp.add_parser('chemin')
    q.add_argument('depart', help='W123, S12, M345, G7, « centre » ou un texte')
    q.add_argument('arrivee')
    q.add_argument('--cites-min', type=int, help='citations minimales des étapes (défaut %d ; 0 : toutes)' % CITES_PISTE)
    q.add_argument('--etapes-max', type=int, help='maillons au plus (défaut 6)')
    q.add_argument('--richesse-min', type=float, help='bits d\'information minimaux du titre des étapes (défaut %g ; 0 : sans filtre)' % RICHESSE_PISTE)
    forme(q)
    communs(q)
    q = sp.add_parser('centre')
    q.add_argument('quoi', nargs='?', help='texte, W123, S12, G7 (défaut : le centre de la carte)')
    communs(q)
    q = sp.add_parser('groupe')
    q.add_argument('id', help='G123')
    q.add_argument('--k', type=int, default=10, help='groupes voisins montrés')
    communs(q)
    return p.parse_args(argv)


def demande_depuis(a):
    dem = {'commande': a.commande}
    for cle in ('textes', 'k', 'par', 'd_min', 'd_max', 'annee_min', 'annee_max', 'cites_min', 'id', 'cellule', 'angle',
                'n', 'd_centre', 'seuil', 'centre', 'depart', 'arrivee', 'chaines', 'etapes_max', 'richesse_min', 'requete', 'relire'):
        v = getattr(a, cle, None)
        if v is not None and v != []:
            dem[cle] = v
    for cle in ('exact', 'preuve'):
        if getattr(a, cle, None):
            dem[cle] = True
    if getattr(a, 'graphe', False):
        dem['graphe'] = True
    if getattr(a, 'mots', None) is not None:
        dem['mots'] = a.mots
    if getattr(a, 'mecanisme', None):
        dem['mecanismes'] = a.mecanisme
    if a.commande == 'centre' and a.quoi:
        dem['centre'] = a.quoi
    if getattr(a, 'elements', None):                            # mesurer : identifiants et textes mêlés
        ids = [x for x in a.elements if re.fullmatch(r'[WSMwsm]\d{1,19}', x.strip())]
        textes = [x for x in a.elements if x not in ids]
        if ids:
            dem['ids'] = ids
        if textes:
            dem['textes'] = textes
    for cle in ('cat', 'couche', 'champs'):
        v = getattr(a, cle, None)
        if v:
            dem[cle] = [x.strip() for x in v.split(',') if x.strip()]
    if getattr(a, 'direction', None):
        try:
            dem['direction'] = [float(x) for x in a.direction.split(',')]
        except ValueError:
            dem['direction'] = a.direction
    return dem


def sortir(objet):
    sys.stdout.write(json.dumps(objet, ensure_ascii=False, separators=(',', ':')) + '\n')
    sys.stdout.flush()


def principal(argv):
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except AttributeError:
        pass
    a = analyser(argv)
    if EDITION and a.commande in ('base', 'codes', 'adaptateur', 'liens'):
        raise SystemExit('« %s » refait la carte : il faut les données complètes. Ici, une édition portable (%s) les remplace pour lire.' % (a.commande, EDITION))
    if a.commande in ('base', 'codes', 'adaptateur', 'liens') and not os.path.exists(F_ELEVE_PT):
        raise SystemExit(portable.refait_la_carte(a.commande))
    if a.commande == 'base':
        return base_cmd(a)
    if a.commande == 'codes':
        return codes_cmd(a)
    if a.commande == 'adaptateur':
        return adaptateur_cmd(a)
    if a.commande == 'servir':
        return servir(a)
    if a.commande == 'liens':
        import liens
        return liens.construire(a)
    try:
        dem = valider(demande_depuis(a))
    except ValueError as e:
        sortir({'erreur': str(e)})
        return 2
    r = demander(dem, a.port) if not a.local and service_ouvert(a.port) else None
    if r is not None and os.path.normcase(r.get('dossier') or '') != os.path.normcase(MOTEUR):
        r = None                                                # le service tourne sur un autre dossier (COSMOS_MOTEUR), ou ne dit
        #                                                         pas lequel (service d'avant le 21/12/2026, erreurs) : calcul ici
    if r is None:
        try:
            with contextlib.redirect_stdout(sys.stderr):          # la sortie standard ne porte que le JSON
                r = Moteur(service=False, processeur=a.processeur, budget_go=a.budget_go).repondre(dem)
            r['via'] = 'local'
        except ValueError as e:
            r = {'erreur': str(e)}
    if a.preuve and 'erreur' not in r:
        if 'preuve' not in r:
            sortir({'erreur': '--preuve : seulement sur une édition portable, et ni pour « etat » ni avec --relire'})
            return 2
        portable.ecrire(os.path.abspath(a.preuve), portable.en_json(r['preuve'], indent=1))
        r['preuve'] = {'fichier': os.path.abspath(a.preuve), 'reponse': r['preuve']['reponse']}
    sortir(r)
    return 1 if 'erreur' in r else 0


if __name__ == '__main__':
    try:
        sys.exit(principal(sys.argv[1:]) or 0)
    except ModuleNotFoundError as e:                             # une bibliothèque manque : une phrase, pas une trace
        portable.bibliotheque_absente(e, sens=True)

# -*- coding: utf-8 -*-
"""L'édition portable du cosmos : tout le cosmos, rangé en fichiers qui se lisent par morceaux.

Mode d'emploi pour qui ne connaît pas le projet : PORTABLE.md. Pour écrire un lecteur ailleurs : FORMAT.md. Ici, le format et les raisons.

L'IDÉE
  Rien n'est laissé de côté. Une petite base reste sur la machine ; le reste est lu par blocs, sur le disque s'il y est, sinon dans le dépôt de
  fichiers d'où vient l'édition. Une demande ne lit que les blocs qu'il lui faut. Mêmes octets, donc même réponse, d'où qu'ils viennent.

LA RÈGLE QUI PRIME : JAMAIS DE FAUX « ABSENT »
  Un bloc est comparé à son empreinte avant d'être cru. Un bloc qui manque, un dépôt muet, une demande trop lourde à lire de loin : une phrase
  d'erreur, jamais un zéro ni une liste coupée.

LA PORTE
  Source.lire(fichier, début, longueur) -> octets. Rien d'autre ne touche au disque ni au réseau. « fichier » est un numéro de la racine.
  Source.prevoir([(fichier, début, longueur)…]) annonce des lectures, pour qu'elles partent ensemble ; elle ne change aucune réponse.
  Un programme enfermé (le noyau) passe par la classe Porte : lire, taille, prevoir, le fichier 0 étant la racine ; tout ce qu'elle rend a été
  comparé à son empreinte. Deux fautes : LectureImpossible (une panne, tout s'arrête) et DemandeFausse (la même sur toute machine).
  Tout ce qui est au-dessus se porte dans un autre langage sans surprise : entiers de taille fixe, petit-boutistes ; tris à départage dit ; nombres
  à virgule seulement où la réponse en montre, avec +, −, ×, ÷ (liens_reels._ln).

LES LOTS
  L'édition est faite d'un socle (les liens réels), puis de lots qu'on lui ajoute : le sens (moteur.py), les mots et les titres exacts, les
  citations, les seize voisins de chaque publication. Elle n'est entière que quand ils y sont tous ; « tailles » le dit. Ajouter un lot n'ajoute
  que des fichiers, et des lignes AU BOUT de la racine. L'édition d'avant est donc le début de la nouvelle : ses blocs n'ont pas bougé, son
  empreinte se recalcule, et une preuve faite sur elle se rejoue toujours.

FICHIERS (dans brut/_cosmos/portable/<nom>/, et les mêmes, à plat, dans un dépôt)
  racine.txt       texte UTF-8, une chose par ligne. SON EMPREINTE EST CELLE DE L'ÉDITION : elle couvre tout, par la table puis les blocs.
      cosmos-edition 2
      nom NOM
      lot NOM                                           ce qui suit, jusqu'au prochain « lot », lui appartient
      valeur NOM ENTIER                                 nombre de notions, de publications…
      fichier NUMÉRO NOM OCTETS SHA-256                 à partir de 1 ; le premier d'un lot est sa table des blocs
      table NOM BASE NOMBRE PAR_BLOC BLOCS PAGE DÉBUT CHAMP:TYPE[:ecarts|:liste]…
                                                        BASE : 1 si elle fait partie de la petite base. PAGE : numéro de sa première page ;
                                                        DÉBUT : octet de cette page dans la table des blocs du lot
      page EMPREINTE                                    une par page, dans l'ordre
  table_<lot>.bin  la table des blocs du lot, par pages de 256 blocs (la dernière de chaque table peut être plus courte) :
                   u32 numéro du fichier, u64 début du premier bloc, puis u32 taille de chaque bloc, puis empreinte de chaque bloc (16 octets).
                   Les blocs d'une page se suivent dans un même fichier.
  <table>_NN.bin   les blocs d'une table, bout à bout. Moins de 2 Go chacun.
  origine.json     (sur la machine seulement) l'adresse du dépôt, si tout n'a pas été téléchargé
  cache.sqlite     (sur la machine seulement) les blocs déjà venus de loin
  ../refus.json    (sur la machine seulement, à côté du dossier) un dépôt qui a refusé, et l'heure avant laquelle rien ne lui est redemandé
  Une empreinte = les 16 premiers octets de SHA-256.

UN BLOC
  PAR_BLOC lignes de la table (moins pour le dernier), comprimées ensemble en DEFLATE nu (RFC 1951). Une fois décomprimé : ses champs l'un après
  l'autre. Un champ d'entiers (u8, u16, u32, u64) : tous les octets de poids faible, puis les suivants… ; « ecarts » : chaque entier est remplacé par
  l'écart au précédent du bloc, modulo 2^8, 2^16… (le premier tel quel) ; « liste » : u32 nombre de valeurs différentes, ces valeurs croissantes, en
  écarts, puis la place (u16) de chaque ligne dans cette liste ; pour des numéros sans ordre qui reviennent souvent. Un champ « texte » : un champ u32 (0 : rien ; sinon octets + 1), puis les
  textes bout à bout en UTF-8. Pourquoi DEFLATE : Python et les navigateurs le lisent déjà, un lecteur tient en 150 lignes, et sur des listes
  d'essai il pèse 1,6 % de plus que zstd.

TABLES (« notion » : les thèmes d'abord, puis les mots-clés, comme dans liens_reels ; « rang » : place d'une publication dans l'édition)
  base :
    notions             nom
    notions_nombres     n, an1, deg, liens, forts, dominant ; n2015, deg2015, forts2015… : publications, première année, voisins à 2 publications
                        ou plus, voisins en tout, lignes de « forts », thème dominant (65535 : aucun)
    notions_sommes      n, deg, liens, forts, forts2015… : pour chaque bloc de « notions_nombres », la somme de la colonne pour toutes les notions
                        d'avant ce bloc. Évite à un lecteur de lire toute la table pour trouver les lignes d'une notion
    themes              cle, nom, sous_champ, champ, domaine
    mots_rares          mots sous le seuil : mot, n
    publications        annee (0 : inconnue), cites ; par rang
    ordres              date, notion, place : les rares lignes de « forts » dont l'ordre ne se recalcule pas (date 0 : « forts »)
    premiers_numeros    premier numéro W de chaque bloc de « par_numero »
  par morceaux :
    listes              rang des publications de chaque notion, croissants, bout à bout (n par notion)
    liens               TOUS les voisins de chaque notion, croissants : voisin, n, an1. Un couple qui n'y est pas n'a aucune publication commune :
                        une absence se lit d'un coup
    dates               pour les voisins à 2 publications ou plus, dans le même ordre : c2015, c2018, c2021 (publications communes jusqu'à cette
                        année), sans (publications communes sans année)
    forts, forts_2015…  les voisins les plus forts (100 au plus) : voisin (croissants), n. L'ordre par force est recalculé à la lecture
    numeros             numéro W ; par rang
    par_numero          tous les numéros W, croissants : numero, bloc (celui de « numeros » où il est). Un numéro qui n'y est pas n'est pas dans le cosmos
    titres              titre ; par rang
    etiquettes          les notions de chaque publication, bout à bout, dans l'ordre où sa source les donne : thèmes, puis mots-clés
    etiquettes_debuts   première ligne d'« etiquettes » de chaque publication, par rang ; une ligne de plus à la fin
  Les publications sont rangées par case (groupe de sens, ou thème principal), citations décroissantes, année, numéro W.

TABLES DU SENS (lot « sens » : ce que lit moteur.py ; les publications y sont dans l'ordre des groupes, un rang = une ligne)
  base :
    axes                prevision : par axe du code, ce qui fait passer du centre d'un groupe au code attendu (« prevu »)
    groupes             n, nq (dont citées seuil_qualite fois ou plus : les premières), d, theme, part, an1 à an3, cat0 à cat7, cat_q0 à cat_q7
    groupes_centres     axe : le centre de chaque groupe, un entier signé par axe, au 1/4096
    cellules_autres     rang, cellule : les rares publications dont la cellule ne se recalcule pas de la direction et de la distance
    echantillon         d, an, cat, cites de 200 000 publications régulièrement espacées : là où SONDE mesure ce qu'un filtre laisse passer
    echantillon_directions, groupes_directions    axe : leur direction ; celle d'un groupe est la moyenne de celles de ses publications. De quoi dessiner le ciel avec la base seule
    echantillon_rangs   rang de chaque ligne de « echantillon » : de quoi en lire le titre, le numéro W et les notions
    annees              publications par année (256 cases, comme le moteur les range)
    mots_comptes        n : combien de titres portent un mot de chaque case (liens.Mots)
    pieces, pieces_octets  les petits fichiers que le moteur lit tels quels (réduction, thèmes, carte et élève allégés, en .npz et .json, jamais en .pt) : nom, date, empreinte, octets
    sujets, sujets_codes, sujets_directions, sujets_cellules, sujets_textes, moissons_cellules
    sources             d'où viennent les fiches récoltées : cle (le fichier de récolte), admise, dedans et dehors (fiches entrées, laissées dehors), nom, licence, mention,
                        adresse, lue, phrase, raison ; la première ligne est OpenAlex. SOURCES.md, dans le dossier de l'édition, dit la même chose pour un lecteur humain
  par morceaux :
    codes               axe : le code de sens de chaque publication, moins le code attendu au centre de son groupe, modulo 256
    reperes             d (distance au centre × 65535), cat, richesse, type, theme, exemplaires ; par rang
    directions          axe : la direction, trois entiers signés par publication
    zone, zone_codes    les publications à 0,35 du centre au plus : d (croissants), rang, et leur code : cette zone se lit sans parcourir la carte
    groupes_vecteurs    le centre de chaque groupe en nombres à virgule, comme le moteur le montre
    groupes_voisins, groupes_representants    voisin, ressemblance, liens ; rang (0xFFFFFFFF : aucun)
    eleve_mots          les vecteurs des mots de l'élève : une question n'en lit que les siens
    moissons, moissons_codes, moissons_directions, moissons_textes
    moissons_origine    numero : celui de la fiche sur la carte entière (M…), croissants ; source : sa ligne dans « sources »

TABLES DES MOTS (lot « mots »)
    mots_listes         rang des publications dont le titre porte un mot de cette case, croissants, bout à bout ; nombre : les mots de ce titre
    mots_debuts         première ligne de « mots_listes » de chaque case (2^26 cases, la fonction est liens.case_mot) ; une ligne de plus à la fin
    titres_exacts       empreinte (16 bits suivants de la clé du titre, liens.cles_titres), rang ; même clé : la plus citée d'abord, puis le plus petit W
    titres_debuts       première ligne de « titres_exacts » de chaque seau (premiers bits de la clé) ; une ligne de plus à la fin

TABLES DES CITATIONS (lot « citations »)
    cite                ce que cite chaque publication : rangs, croissants, bout à bout ; seulement ce qui est dans le cosmos
    citee               qui cite chaque publication, de même : les mêmes couples, pris dans l'autre sens (vérifié en construisant)
    cite_debuts, citee_debuts   première ligne de chaque publication, par rang ; une ligne de plus à la fin

TABLES DES SEIZE VOISINS (lot « seize_voisins » : le graphe que lisent « voisins --graphe » et le « grow » de SONDE)
    proches             ecart : seize lignes par publication, par rang. Ses seize plus proches par le sens, rangs croissants : le premier moins le rang
                        de la publication (modulo 2^32), puis l'écart de chacun au précédent
    sujets_proches, moissons_proches   de même, mais le premier est le rang tel quel

PREUVE REJOUABLE
  Chaque réponse porte « preuve » : l'empreinte de l'édition, la demande comme on la taperait après liens_reels.py, l'empreinte de la réponse, et ce
  qui a été lu (nombre de blocs, octets, empreinte de leur liste ; ni la base ni la table des blocs n'y sont). « rejouer » relance la demande et compare ;
  « --lectures F » écrit la liste : fichier, début, longueur, empreinte. Un juge n'a besoin que de la base et de ces blocs-là.

COMMANDES (depuis la racine du dépôt ; construire et comparer demandent les données complètes)
  python cosmos/portable.py installer ADRESSE|DOSSIER --empreinte E [--tout]      (--sans-empreinte au lieu de --empreinte E : l'édition est crue sur parole)
                                      la base seulement (le reste sera lu de loin), ou tout. Chaque fichier est vérifié ; reprend après une coupure, et remplace un fichier abîmé
  python cosmos/portable.py tailles   ce qui est installé, et ce que cela pèse
  python cosmos/portable.py verifier  relit chaque fichier présent et compare son empreinte
  python cosmos/portable.py sources   les sources des fiches récoltées, leurs licences et leurs mentions, une ligne de JSON par édition ; refait SOURCES.md s'il manque
  python cosmos/portable.py modele    prend chez son auteur le modèle de langue que demandent les recherches avec un texte (2,3 Go, une fois) ; à la personne de la lancer, jamais à un agent
  python cosmos/portable.py rejouer PREUVE.json [--lectures F]      relance la demande d'une preuve (- : lue sur l'entrée) et compare
  python cosmos/portable.py construire NOM [--jusqua LOT] [--sources LISTE.json]      reprend table par table ; --jusqua : s'arrête après ce lot, l'édition est déjà
                                      lisible dans NOM.en_cours ; relancer sans lui, ou jusqu'à un lot plus loin, ajoute le reste. S'arrête sous 15 Go libres.
                                      --sources : les sources admises (FORMAT.md, partie 9) ; sans elle, les fiches récoltées ne se construisent pas
  python cosmos/portable.py comparer NOM [--demandes 1000] [--graine 1] [--operations lien,absents,…] [--journal F.jsonl]
                                      l'édition répond-elle comme les données complètes ? Reprend si le journal existe
Variables : COSMOS_PORTABLE=<dossier d'une édition> : lire celle-là, même si les données complètes sont là. COSMOS_LECTURE_MAX_MO (300) : au-delà, une
demande est refusée au lieu de lire de loin. COSMOS_CACHE_MO (2000). COSMOS_EN_VOL (16, jamais plus) : demandes à la fois. COSMOS_PAUSE=<fichier> : tant qu'il existe,
« construire » et « comparer » attendent ; de même pour le fichier nommé dans brut/_pause.txt, s'il y en a un.
"""
import argparse
import base64
import bisect
import collections
import contextlib
import errno
import functools
import hashlib
import importlib.util
import itertools
import json
import math
import os
import re
import shutil
import sys
import sysconfig
import threading
import time
import zlib

ICI = os.path.dirname(os.path.abspath(__file__))
EDITIONS = os.path.join(os.path.dirname(ICI), 'brut', '_cosmos', 'portable')
ENTETE = 'cosmos-edition 2'
PAR_PAGE = 256                                 # blocs par page de la table
FICHIER_MAX = 1_800_000_000                    # un fichier joint à une version GitHub reste sous 2 Go (une page peut encore dépasser d'autant)
LOTS = ('socle', 'sens', 'mots', 'citations', 'seize_voisins')      # l'édition est entière quand ils y sont tous
LOTS_MAX = 100                                 # une racine n'en annonce pas plus : au-delà, la lire prendrait des secondes
ECART = 32_768                                 # octets : deux blocs plus proches que cela partent dans la même demande de plage
PLAGE_MAX = 8_000_000                          # octets par demande de plage
CLIENT = 'edition-portable/1'                  # le nom que ce programme donne à tout site, toujours le même : ni personne, ni machine, ni projet
EN_VOL = max(1, min(16, int(os.environ.get('COSMOS_EN_VOL', 16))))      # demandes de plage en même temps, au plus ; jamais plus de seize
RENVOI = 1500                                  # secondes : l'adresse signée où un dépôt renvoie est redemandée avant qu'elle expire
ATTENTE = 60                                   # secondes : attente demandée par un dépôt, respectée une fois jusque-là ; au-delà, refus
REFUS, REFUS_MAX = 3600, 86_400                # secondes : un dépôt qui dit d'attendre sans dire combien ; et le plus long refus retenu (celui d'un 401 ou d'un 403 sans durée, ou de la troisième fois de suite)
MUET = 60                                      # secondes : une attente ne reste pas plus longtemps sans une phrase
DUREE, DEBIT_MIN = 90, 8000                    # secondes, octets par seconde : une demande, renvois compris, finit en DUREE, plus le temps de ses octets à ce débit-là ; sinon le dépôt fait traîner, et on s'arrête
RACINE_MAX = 8_000_000                         # octets de racine.txt, au plus : celle du cosmos entier en fait un million
PREVU_MAX = 64_000_000                         # octets annoncés et pas encore lus, au plus ; une annonce qui dépasse est ignorée
LIRE_MAX = 64_000_000                          # octets demandés en une fois à la porte, au plus
DEMANDES_DITES = 300                           # demandes de plage pour une seule réponse : au-delà, c'est dit
LECTURE_MAX = int(float(os.environ.get('COSMOS_LECTURE_MAX_MO', 300)) * 1e6)
CACHE_MAX = int(float(os.environ.get('COSMOS_CACHE_MO', 2000)) * 1e6)
REGARD = 20                                    # constructeur : secondes entre deux regards pendant une pause
MEMOIRE_BLOCS = 128_000_000                    # octets de blocs décomprimés gardés en mémoire
BLOC_MAX = 32_000_000                          # octets d'un bloc une fois décomprimé, au plus, et autant pour ses textes : une édition qui en annonce plus est refusée
LUS_MAX = 3_000_000_000                        # octets décomprimés pour une seule lecture, au plus
ENTIERE_MAX = 600_000_000                      # octets d'une table lue en entier, au plus : la plus grosse que l'ouverture lise ainsi en fait 110 millions
GONFLE = 1032                                  # DEFLATE ne rend jamais plus d'octets que cela pour un octet compressé
PIECE_MAX = 200_000_000                        # octets d'un petit fichier du moteur une fois décomprimé, au plus
JSON_MAX = 4_000_000                           # la même chose pour un .json, que Python déplie en objets bien plus gros que lui
VAGUE = 8_000_000                              # entiers lus au plus par vague quand une demande en veut beaucoup
BLOCS_VAGUE = 2048                             # blocs d'une colonne tenus en mémoire à la fois
DEPLIEES = 1 << 18                             # publications dont les citations ou les étiquettes sont lues d'un coup
MEMOIRE_MO = 6000                              # constructeur : mémoire vive au plus
LIBRE_MIN = 5e9                                # constructeur : octets de mémoire libres sur la machine sous lesquels il s'arrête ; relancé, il reprend
DISQUE_MIN = 15e9                              # constructeur : octets libres sur le disque de l'édition sous lesquels il s'arrête ; relancé, il reprend
HEBERGE = (1_900_000_000, 1000)                # constructeur : octets d'un fichier, et nombre de fichiers, qu'une édition ne dépasse pas : un hébergeur gratuit doit pouvoir la prendre
RETIREE = '[adresse retirée]'                  # ce qui remplace une adresse mail dans un titre de l'édition (FORMAT.md, partie 9)
# Une adresse mail : un nom collé à une arobase (ou à « (at) », ou à son écriture en HTML), une liste de noms entre crochets, ou un mot suivi d'une arobase entre deux espaces ;
# puis un nom de domaine qui finit par deux lettres ou une terminaison connue, même collé au mot d'après (« x@example.orgFull text »). Un nom de compte (« @marque.id ») n'en est
# pas une, sauf chez une messagerie (« @gmail.com »)
# D'autres sont écrites pour échapper aux robots (« nom [at] exemple [dot] org », « nom at exemple dot org », « nom(a)exemple.fr ») ou coupées par des espaces (« nom@ exemple. fr »)
AROBASE = r'(?:[@＠﹫]|&#64;|&#x40;|&commat;|[(\[{]\s?(?:at|AT)\s?[)\]}])'
ADRESSE_EN_MORCEAUX = {
    'ordinaire': r"(?:(?:[«L».+%'&=]{1,64}|\{[^{}]{1,200}\}|\[[^\[\]]{1,200}\]|\([^()]{1,99}\))(?:\s?(?=«A»\s)|(?=«A»))|(?<=\w)(?=«A»)|(?=«A»\s?(?i:«messagerie»)\.))«A»\s?(?:[«L»]{1,63}\.){1,8}(?:\s(?=«C»\b))?"
                 r"(?:(?i:«autre»)(?![«L»])|(?i:«C»)|[A-Za-z]{2}(?![«L»])|[a-z]{2}(?=[A-Z]))",
    'L': r'A-Za-z0-9À-ɏ‐‑_\-', 'A': AROBASE, 'C': '(?:com|org|net|edu|gov)', 'messagerie': 'gmail|yahoo|ymail|hotmail|outlook|live|icloud|aol|qq|163|126|mail|yandex',
    'autre': 'mil|int|info|biz|name|pro|aero|coop|museum|mobi|asia|cat|jobs|tel|travel|bitnet',
    # le point en lettres : l'arobase peut l'être aussi, seule entre deux blancs ; le domaine finit par une vraie terminaison (« at the Dot and » n'est pas une adresse)
    'en lettres': r"«début»(?:[«L»]{1,63}«point»){0,2}[«L».+%'&=]{2,64}(?:\s{0,2}«A»\s{0,2}|\s?[\[({<]\s?(?i:at|arroba|arobase)\s?[\])}>]\s?|\s{1,2}(?i:at)\s{1,2})(?!(?i:the|a|an|this|that|each|every|one|single|double|quantum|same)\b)"
                  r"(?:[«L»]{1,63}(?:\.|«point»)){0,5}[«L»]{1,63}«point»(?:[«L»]{1,63}(?:\.|«point»)){0,3}(?i:«C»|«autre»|«pays»)(?![«L»])",
    'début': r"(?<![«L».+%'&=])", 'point': r'(?:\s?[\[({<]\s?(?i:dot|punkt|punto|ponto|point)\s?[\])}>]\s?|\s{1,2}(?i:dot)\s{1,2})',
    'a entre parenthèses': r"«début»[«L».+%'&=]{2,64}[\[(<][aä][)\]>](?:[a-z0-9\-]{2,63}\.){1,5}(?:«C»|«autre»|«pays»)(?![«L»])",
    # des espaces au milieu : après l'arobase ou dans le domaine, tout en minuscules ; juste avant elle seulement, c'est un nom de compte (« Marque @marque.id »), sauf derrière « mail »
    'coupée': r"«début»[«L».+%'&=]{2,64}(?:\s{1,2}«A»\s{1,2}|«A»\s{0,2})(?:[a-z0-9\-‐‑]{2,63}\s?\.\s{0,2}){1,6}(?:«C»|«autre»|«pays»)(?![«L»])",
    'derrière mail': r"(?:(?<=[Mm]ail)|(?<=[Mm]ail[:)\s])|(?<=[Mm]ail[:)]\s)|(?<=[Mm]ail\s:\s))[«L».+%'&=]{2,64}\s{0,2}«A»\s{0,2}(?:[«L»]{2,63}\s?\.\s{0,2}){1,6}(?:(?:«C»|«autre»|«pays»)|Com|Org|Edu|Ru|Ca)(?![«L»])",
    # l'espace avant l'arobase seulement : un nom tout en minuscules, ou avec un point, ou un domaine d'université ou d'État ; jamais « @marque.id », « .co » ni « .me »
    'espace avant': r"(?<![«L».@])(?!(?i:a|an|and|as|at|by|da|dan|de|del|di|du|e|el|en|et|for|from|in|is|la|le|les|no|of|on|or|ou|par|pour|sur|the|to|und|via|von|with|y)\s)"
                    r"(?:(?:[a-z0-9][a-z0-9._+\-]{1,63}|[«L»]{1,40}(?:\.[«L»]{1,40}){1,3})\s{1,2}[@＠](?:[a-z0-9\-]{2,63}\s?\.\s{0,2}){1,6}(?:«C»|«autre»|(?!(?:id|co|me)(?![«L»]))(?:«pays»))|[«L».]{2,64}\s{1,2}[@＠](?:[«L»]{2,63}\.){1,6}(?:edu|gov|mil))(?![«L»])",
    'longue': r"(?<![«L».])[a-z0-9][a-z0-9.\-_+]{1,63}«A»(?:[a-z0-9\-]{2,63}\.){1,6}(?:«fins»)(?![«L».@])",
    'fins': 'social|online|website|site|club|shop|store|tech|science|academy|university|institute|cloud|email|network|center|foundation|international|group|agency|xyz|berlin|nrw|koeln|hamburg|bayern|tirol|wien|swiss|scot|wales|eus|gal|bzh|paris|london|tokyo|software|global|media|society|cafe|fun|art|kids',
    'pays': 'ac|ae|ar|at|au|bd|be|bg|br|by|ca|ch|cl|cn|co|cr|cu|cy|cz|de|dk|dz|ec|ee|eg|es|eu|fi|fr|ge|gh|gr|hk|hr|hu|id|ie|il|in|ir|is|it|jo|jp|ke|kr|kz|lb|lk|lt|lu|lv|ma|me|mk|mx|my|ng|nl|no|np|nz|pe|ph|pk|pl|pt|py|qa|ro|rs|ru|sa|se|sg|si|sk|su|sy|th|tn|tr|tw|ua|ug|uk|us|uy|uz|ve|vn|za|zm|zw'
            '|al|az|ba|bh|bn|bo|bw|cm|fj|gt|iq|jm|kg|kh|kw|li|ly|md|mg|mn|mt|mu|mw|mz|om|pa|ps|rw|sd|sn|sv|tj|tt|tz|ye'}
ADRESSE = '(?:«ordinaire»|«en lettres»|«a entre parenthèses»|«coupée»|«derrière mail»|«espace avant»|«longue»)'
while '«' in ADRESSE:
    ADRESSE = re.sub('«(.+?)»', lambda m: ADRESSE_EN_MORCEAUX[m[1]], ADRESSE)
ADRESSE = re.compile(ADRESSE)
AROBASE = re.compile(AROBASE + r'|(?i:\bdot\b|[\[({<]\s?(?:dot|punkt|punto|ponto|point)\s?[\])}>])|[\[(<][aä][)\]>]')      # aucune adresse sans cela
AROBASE_OCTETS = re.compile('@|＠|﹫|&#64;|&#x40;|&commat;|[(\\[{][ ]?(?:at|AT)[ ]?[)\\]}]|(?i:dot|punkt|punto|ponto|point)|[\\[(<](?:a|ä)[)\\]>]'.encode('utf-8'))
NUMERO_RETIRE = '[numéro retiré]'              # ce qui remplace un numéro de téléphone (même partie)
# Un numéro de téléphone. Un nombre seul n'en est un que sous une écriture qui ne sert qu'à cela ; toute autre suite de chiffres demande un mot qui l'annonce. « nom » : le morceau de ce nom
NUMERO_EN_MORCEAUX = {
    # avec l'indicatif du pays : dix à quatorze chiffres après un signe + ; sans ce signe, le Nigeria, les Émirats et l'Arabie seulement
    'signe': r'(?:[+＋]{1,2}\(?|(?:^|(?<=[(:\[])|(?<=:\s))\+\s\(?)(?!0\.|[0-9]{1,3}\.(?:\s|[0-9]{1,2}\s?[()]|[0-9]{5}))[0-9](?:«P»«C»){7}(?:«T»«C»){2,3}(?:[.\-–]?«C»){0,3}(?![0-9])',
    'pays': r'(?:0?234[\s\-]?[789][01]|(?:00?)?971[\s\-]?5[0-9]|00?966[\s\-]?5[0-9])(?:[\s\-]?«C»){7,8}(?![0-9])',
    # l'Amérique du Nord : (303) 555-0100, 303-555-0100, 303.555.0100 ; ses numéros gratuits : 1-800-555-0100, 18005550100, 800 555 0100, et brouillés exprès : 1+800+555+0100, 1=800==555!!0100
    'nord': r'(?:1(?:[\s.\-–]{1,3}|(?=\()))?(?:\([2-9][0-9]{2}\)[\s\-–]{0,2}[2-9][0-9]{2}[\s.\-–][0-9]{4}|[2-9][0-9]{2}(?:-[2-9][0-9]{2}-|\.[2-9][0-9]{2}\.)(?!«année»)[0-9]{4})(?!\s?[ncmµμ]m\b|[0-9A-Za-z/]|[.\-–][0-9A-Za-z])',
    'gratuit': r'(?:1[«B»(]{0,4}«8»[«B»)]{0,4}|«8»[\s\-])[0-9]{3}[«B»]{0,4}«C»{4}(?![0-9])',
    '8': r'8(?:00|88|77|66|55|44|33)', 'B': r'\s.\-–~+=!*^_#|',
    # les mêmes, brouillés par n'importe quels signes (1➔800➔555➔0100, 1(800)(555)(0100), 1/800/555/01+00, 1.8.0.0.5.5.5.0.1.0.0) ; jamais une virgule, ni une année au bout
    'brouillé': r'(?<![0-9])(?<![0-9][.\-–/,:])1(?:(?:«S»{1,4}«8»«S»{1,4}[0-9]{3}«S»{0,4}|(?:«8»«S»{1,4}|«S»{1,4}«8»)[0-9]{3}«S»{1,4})(?:(?<=[\s(])(?!«année»)|(?<![\s(]))[0-9]{4}(?![0-9]|[.\-–/][0-9])'
                r'|«R»{1,4}«8»«R»{1,4}[0-9](?:«R»{0,4}[0-9]){6}(?![0-9]|«R»[0-9])|(?<![0-9][|*]1)(?P<un>«R»)8(?P=un)(?:0(?P=un)0|8(?P=un)8|7(?P=un)7|6(?P=un)6|5(?P=un)5|4(?P=un)4|3(?P=un)3)(?:(?P=un)[0-9]){7}(?![0-9]|(?P=un)[0-9]))'
                r'|(?<=[^\w]_)1-?«8»-?[0-9]{7}(?![0-9A-Za-z])',
    # les deux signes écrits par leur code, dans S et R : des lettres pour Python, que des titres de pourriel mettent entre les chiffres
    'S': r'(?:[^\w\n,;、。]|[_' '\u5350\u534d' r'])', 'R': r'(?:[^\w\s,;、。]|[' '\u5350\u534d' r'])',
    # les portables du Nigeria (0803 555 0100) et d'Indonésie (0812-5550-1000) : onze à treize chiffres
    'portable': r'(?:(?:\(0\)|[0O])[789][01O](?:«T»«C»){8}|08[1-9](?:«T»[0-9]){8,10})(?![0-9]|\s[0-9]{1,3}(?![0-9])|\.[0-9A-Za-z])',
    # un portable turc, avec ses espaces : 0555 010 00 00 (sur toute la source, rien d'autre ne s'écrit ainsi)
    'turc': r'(?:\(0\s?5[0-9]{2}\)|0\s?5[0-9]{2})\s[0-9]{3}\s[0-9]{2}\s[0-9]{2}(?![0-9])',
    'seul': r'(?:«signe»|«pays»|«nord»|«gratuit»|«portable»|«turc»)',
    # annoncé par un mot, vingt signes au plus sans chiffre : sept à quatorze chiffres, qui ne commencent ni par une année ni par une date
    'annonce': r'(?i:t[eé]l[eé]phones?|tel[eé]fonos?|telefones?|telefon|telefax|facsimil(?:e|é)|phones?|t[eé]l(?!-[0-9]{7})(?=[^\w]{0,9}(?:(?:no|nr|num|number|fax|office|home|int)[^\w]{0,5})?[0-9(+])|telp|tlp|telf|fax|hot\s?line(?!-[a-z])|help\s?line|toll\s?free|whats\s?app|call\s?girls?|тел|телефоны?|факс)'
               r'|電話|电话|手机|手機|传真|전화|هاتف|واتساب|[☎☏✆📞📱📲]',
    'annoncé': r'(?![\s(+]*«date»)[+(]{0,2}[0-9](?:«P»[0-9]){5}(?:«T»[0-9]){1,4}(?:[.\-–]?[0-9]){0,4}(?![0-9])',
    # annoncé par un mot plus vague : il lui est collé, commence par 0 et a dix chiffres au moins
    'appel': r'(?i:calls?|calling|contacts?|dial|mobiles?|mob|cel(?!-)|cell|cellphone|wa|hp|gsm|sms|kontak|hubungi)(?![^\W\d_])(?:[^0-9A-Za-z]{0,6}(?i:no|nos|number|us|now|at|on|or|me)\b)?[^0-9A-Za-z]{0,6}?',
    'appelé': r'\(?(?!«date»)0(?:«P»[0-9]){5}(?:«T»[0-9]){4}(?:[.\-–]?[0-9]){0,4}(?!/?[0-9])',
    'date': r'(?:(?:1[4-9]|20)[0-9]{2}(?![0-9])|[0-3]?[0-9][/.\-][0-3]?[0-9][/.\-](?:[0-9]{2}){1,2}(?![0-9]|[/.\-][0-9])|[0-9]{1,2}/[0-9]{4})',
    'P': r'(?!(?:\s{1,3}|\s[\-–—]\s)\(?«année»)[\s().\-–−‐‑/]{0,3}', 'T': r'(?!(?:\s{1,3}|\s[\-–—]\s)«année»|\s\.\s)[\s.\-–−‐‑/]{0,3}',      # ce qui sépare deux chiffres ; une année après un blanc n'est plus du numéro
    'année': r'(?:19[5-9]|20[0-3])[0-9](?![0-9])', 'C': '[0-9O]'}
# d'autres numéros à la suite partent d'un seul coup : sans cela, relire le titre en trouverait de nouveaux
NUMERO = (r'(?:(?<![0-9])«signe»|(?<![0-9A-Za-z_])«turc»|(?<![0-9A-Za-z_])(?<![0-9A-Za-z\]][.\-–/])«seul»|(?P<mot>(?<![^\W\d_])(?:«annonce»)(?![^\W\d_])[^0-9\[]{0,20}?)(?=[0-9(+])«annoncé»|(?P<appel>(?<![^\W\d_])«appel»)(?<![0-9A-Za-z])«appelé»)'
          r'(?:[\s\-–/|,;:&)}\]({\[]{0,3}«seul»)*|«brouillé»')
while '«' in NUMERO:
    NUMERO = re.sub('«(.+?)»', lambda m: NUMERO_EN_MORCEAUX[m[1]], NUMERO)
NUMERO = re.compile(NUMERO)
CHIFFRES_OCTETS = re.compile(rb'[0-9](?:[^0-9A-Za-z]{0,16}[0-9O]){6}')      # aucun numéro sans cela
CODE = re.compile(r'(?:ISBN|ISSN|doi|DOI|PMID)(?:[^A-Za-z]|\([A-Za-z. ]{2,12}\)){0,60}$')      # ce qui le précède : ce n'est pas un téléphone
FILS = int(os.environ.get('COSMOS_FILS', 4))   # constructeur : blocs comprimés en même temps ; les octets écrits n'en dépendent pas
PAQUET = 8_000_000                             # constructeur : entiers traités d'un coup
RANGES = 30_000_000                            # constructeur : publications triées d'un coup
GROSSE = 24_000_000                            # constructeur : occurrences de notions dont les voisins sont comptés d'un coup (une lecture de toutes les étiquettes) ; à 40 millions, les mots-clés demandaient plus de 6 Go
SEAU = 4_000_000                               # constructeur : titres rangés d'un coup
CITATIONS = 250_000_000                        # constructeur : citations rangées d'un coup (une lecture de toute la liste d'origine)
PORTION = 1024                                 # constructeur : publications de suite que ce rangement ne sépare pas
LIGNES = {'notions': 4096, 'notions_nombres': 16384, 'themes': 4096, 'mots_rares': 4096, 'publications': 4096, 'listes': 16384, 'liens': 16384,
          'dates': 16384, 'ordres': 4096, 'numeros': 1024, 'titres': 256, 'par_numero': 4096, 'premiers_numeros': 16384, 'etiquettes': 16384,
          'etiquettes_debuts': 1024, 'codes': 256, 'reperes': 1024, 'directions': 1024, 'zone_codes': 256, 'groupes_centres': 1024, 'groupes_vecteurs': 64,
          'groupes_voisins': 64, 'groupes_representants': 512, 'eleve_mots': 4, 'mots_comptes': 65536, 'echantillon': 65536, 'echantillon_directions': 65536, 'echantillon_rangs': 65536, 'groupes_directions': 65536, 'pieces_octets': 1 << 20,
          'moissons_codes': 1024, 'moissons_textes': 256, 'mots_listes': 16384, 'cite_debuts': 1024, 'citee_debuts': 1024,
          'proches': 256, 'sujets_proches': 256, 'moissons_proches': 256}      # lignes par bloc ; les autres : 4096
# Ce que contient une édition : lot, table, nombre de lignes, champs. FORMAT.md, partie 9, porte le même texte et dit comment il se lit (un essai compare les deux)
VALEURS = {'socle': 'publications notions themes voisins_forts seuil', 'sens': 'axes groupes_proches zone graphe mots mot_vide'}
FORME = '''
socle notions notions nom:texte
socle notions_nombres notions n:u32 an1:u8 deg:u32 liens:u32 forts:u32 dominant:u16>themes? nAAAA:u32 degAAAA:u32 fortsAAAA:u32
socle notions_sommes? notions_nombres/ n:u64 deg:u64 liens:u64 forts:u64 fortsAAAA:u64
socle themes themes cle:texte nom:texte sous_champ:texte champ:texte domaine:texte
socle mots_rares - mot:texte n:u32
socle ordres - date:u16 notion:u32>notions place:u8
socle publications publications annee:u16 cites:u32
socle numeros publications numero:u64
socle titres publications titre:texte
socle par_numero publications numero:u64< bloc:u32>numeros/
socle premiers_numeros par_numero/ numero:u64<
socle listes =n rang:u32>publications^
socle liens =liens voisin:u32>notions^ n:u32+ an1:u8
socle dates =deg cAAAA:u32 sans:u32
socle forts =forts voisin:u32>notions^ n:u32+
socle forts_AAAA =fortsAAAA voisin:u32>notions^ n:u32+
socle etiquettes - notion:u32>notions
socle etiquettes_debuts publications+1 debut:u64>>etiquettes
sens axes axes prevision:u32
sens groupes - n:u32 nq:u32 d:u16 theme:u16>noms part:u8 an1:u8 an2:u8 an3:u8 cat[8]:u32 cat_q[8]:u32
sens groupes_centres axes*#groupes axe:u16
sens groupes_vecteurs axes*#groupes axe:u32
sens groupes_voisins groupes_proches*#groupes voisin:u32>groupes ressemblance:u16 liens:u32
sens groupes_representants 5*#groupes rang:u32>publications?
sens groupes_directions? 3*#groupes axe:u16
sens reperes publications d:u16 cat:u8>8 richesse:u8 type:u8 theme:u16>noms exemplaires:u32
sens directions 3*publications axe:u16
sens codes axes*publications axe:u8
sens cellules_autres - rang:u32>publications< cellule:u32
sens zone - d:u16<= rang:u32>publications
sens zone_codes axes*#zone axe:u8
sens echantillon - d:u16 an:u8 cat:u8>8 cites:u8
sens echantillon_directions? 3*#echantillon axe:u16
sens echantillon_rangs? #echantillon rang:u32>publications
sens annees 256 n:u32
sens mots_comptes - n:u32
sens eleve_mots - valeur:u32
sens pieces - nom:texte date:texte empreinte:texte octets:u32
sens pieces_octets - octet:u8
sens sujets? - d:u16 cat:u8>8 an:u8 theme:u16>noms cites:u8 ex:u16
sens sujets_codes?sujets axes*#sujets axe:u8
sens sujets_directions?sujets 3*#sujets axe:u16
sens sujets_cellules?sujets - rang:u32>sujets< cellule:u32
sens sujets_textes?sujets #sujets titre:texte ref:texte
sens moissons? - d:u16 cat:u8>8 an:u8 theme:u16>noms cites:u8 ex:u16
sens moissons_codes?moissons axes*#moissons axe:u8
sens moissons_directions?moissons 3*#moissons axe:u16
sens moissons_cellules?moissons - rang:u32>moissons< cellule:u32
sens moissons_textes?moissons #moissons titre:texte url:texte type_source:texte
sens sources?moissons - cle:texte admise:u8>2 dedans:u32 dehors:u32 nom:texte licence:texte mention:texte adresse:texte lue:texte phrase:texte raison:texte
sens moissons_origine?moissons #moissons numero:u32< source:u16>sources
mots mots_listes - rang:u32>publications^ nombre:u8
mots mots_debuts - debut:u64>>mots_listes
mots titres_exacts - empreinte:u16^= rang:u32>publications
mots titres_debuts - debut:u32>>titres_exacts
citations cite - rang:u32>publications^
citations cite_debuts publications+1 debut:u64>>cite
citations citee #cite rang:u32>publications^
citations citee_debuts publications+1 debut:u64>>citee
seize_voisins proches K*publications ecart:u32~publications
seize_voisins sujets_proches? K*#sujets ecart:u32~publications
seize_voisins moissons_proches? K*#moissons ecart:u32~publications
'''
D_ZONE = 0.35                                  # la zone du centre rangée à part : les publications à cette distance au plus
REJOUABLES = ('lien', 'absents', 'voisins', 'chaine', 'trouver', 'cite', 'citee', 'flux', 'absents_cit')
# ce qu'une preuve peut demander à liens_reels.py : combien de noms (au moins, au plus), et ces réglages-là, écrits comme liens_reels._debut les note. (bas, haut) : un entier ;
# un type : un nombre ; None : rien à sa suite ; str : un texte ; des mots : l'un d'eux. Tout le reste est refusé sans être essayé
_K, _TYPE, _N = (1, 1000), ('mot', 'theme', 'tout'), (0, 2 ** 31)
PERMIS = {'lien': (2, 2, {}), 'chaine': (2, 2, {'--n-min': _N}), 'trouver': (1, 1, {'--k': _K}), 'voisins': (1, 1, {'--k': _K, '--type': _TYPE, '--n-min': _N}),
          'cite': (1, 1, {'--k': _K}), 'citee': (1, 1, {'--k': _K}), 'flux': (1, 2, {'--k': _K}),
          'absents_cit': (1, 1, {'--k': _K, '--absence': ('forte', 'faux'), '--fige': (1900, 2100), '--type': _TYPE, '--taille-min': _N, '--champ': str, '--loin': None,
                                 '--max-liens': _N, '--absence-graphe': None}),
          'absents': (1, 1, {'--k': _K, '--type': _TYPE, '--taille-min': _N, '--taille-max': _N, '--domaine': str, '--champ': str, '--loin': None, '--fige': (1900, 2100),
                          '--score': ('aa', 'ra', 'cn'), '--max-liens': _N, '--absence-graphe': None, '--variantes': None, '--attendu-min': float})}
_PERIPHERIQUES = r'(?!(?:con|nul|aux|prn|(?:com|lpt)[0-9])(?![a-z0-9_-]))'       # sous Windows, « nul.bin » n'est pas un fichier : jamais un de ces noms
NOM = re.compile(_PERIPHERIQUES + r'[a-z0-9][a-z0-9-]{0,39}', re.ASCII)
FICHIER = re.compile(_PERIPHERIQUES + r'[a-z0-9_]{1,40}\.bin', re.ASCII)
PIECE = re.compile(r'(?:liens/)?' + _PERIPHERIQUES + r'[a-z0-9_]{1,40}\.(?:npz|json)', re.ASCII)
ENTIER = re.compile('0|[1-9][0-9]{0,17}')         # « int » de Python prendrait aussi « +1 », « 1_0 » et « 007 » : un autre lecteur, non
TYPES = {'u8': 1, 'u16': 2, 'u32': 4, 'u64': 8, 'texte': 4}


def note(*a):
    print(time.strftime('[%H:%M:%S]'), *a, file=sys.stderr, flush=True)


@functools.lru_cache(maxsize=None)
def dire_une_fois(texte):
    note(texte)


def lire_json(*chemin):
    with open(os.path.join(*chemin), encoding='utf-8') as f:
        return json.load(f)


def lire_reponse(octets):
    """Le JSON d'une réponse mise en fichier par « > ». PowerShell 5.1, celui de Windows, l'écrit en UTF-16, après avoir pris chaque octet d'un accent pour une lettre : on le défait."""
    if octets[:2] not in (b'\xff\xfe', b'\xfe\xff'):
        return json.loads(octets.decode('utf-8-sig'))
    texte = octets.decode('utf-16')
    for page in ('cp1252', 'cp850', 'cp437'):                    # l'ancien Windows, puis les consoles d'Europe et d'Amérique. Dans cet ordre : cp1252 ne sait pas écrire un « é » abîmé par les deux autres
        try:
            return json.loads(b''.join(bytes([ord(x)]) if page == 'cp1252' and '\x80' <= x < '\xa0' else x.encode(page) for x in texte).decode('utf-8'))
        except ValueError:
            pass
    return json.loads(texte)


def ecrire(chemin, octets):
    """D'un seul coup : un fichier à moitié écrit n'existe jamais sous son nom, même après une coupure de courant. Le nom d'attente est à ce fil seul : deux
    programmes peuvent écrire le même fichier."""
    os.makedirs(os.path.dirname(chemin), exist_ok=True)
    attente = '%s.%d.%d.tmp' % (chemin, os.getpid(), threading.get_ident())
    try:
        with open(attente, 'wb') as f:
            f.write(octets)
            f.flush()
            os.fsync(f.fileno())                                 # sans cela, le nom peut arriver sur le disque avant le contenu
        nommer(attente, chemin)
    except BaseException:
        retirer(attente)
        raise


def nommer(attente, chemin):
    """Donne son vrai nom à un fichier fini. Windows refuse tant qu'un autre programme lit celui qui le porte déjà : on attend un peu."""
    for essai in range(50):
        try:
            return os.replace(attente, chemin)
        except PermissionError:
            if os.name != 'nt' or essai == 49:
                raise
            time.sleep(0.05)


def lu_ou_rien(chemin):
    """Les octets d'un fichier ; None s'il n'existe pas, ou plus : Windows répond « interdit », un instant, d'un fichier en train de disparaître."""
    for essai in range(50):
        try:
            with open(chemin, 'rb') as f:
                return f.read()
        except FileNotFoundError:
            return None
        except PermissionError:
            if os.name != 'nt' or essai == 49:
                raise
            time.sleep(0.05)


def retirer(chemin):
    """Ce fichier n'est plus là, que ce soit nous ou un autre programme qui l'ait retiré ; tenu par un autre (Windows), il reste."""
    try:
        os.remove(chemin)
    except (FileNotFoundError, PermissionError):
        pass


def taille_de(chemin):
    """Ses octets ; 0 s'il n'existe pas, ou plus."""
    try:
        return os.path.getsize(chemin)
    except FileNotFoundError:
        return 0


class Verrou:
    """Un travail à un seul programme à la fois. C'est le système qui tient le verrou, et il le rend tout seul quand le programme meurt : rien à dater, donc ni attente
    après une coupure nette, ni verrou pris à un programme lent mais vivant."""

    def __init__(self, chemin):
        self.chemin, self.f, self.refus = chemin, None, 0

    def prendre(self):
        """Vrai s'il est à nous ; faux si un autre le tient. Un dossier où l'on n'écrit pas : l'erreur du disque, pas une attente sans fin."""
        f = None
        try:
            f = open(self.chemin, 'ab')
            if os.name == 'nt':
                import msvcrt
                f.seek(0)
                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
                if not os.path.samestat(os.fstat(f.fileno()), os.stat(self.chemin)):      # celui d'avant vient de le rendre et de le retirer : ce fichier-ci n'a plus de nom
                    raise FileNotFoundError
        except (BlockingIOError, PermissionError, FileNotFoundError) as e:
            if f:
                f.close()
            else:
                self.refus += 1                                  # Windows répond aussi cela d'un fichier en train de disparaître : il a le temps de partir
                if os.name != 'nt' or isinstance(e, FileNotFoundError) or self.refus > 20:
                    raise
            return False
        except OSError:                                          # un disque qui ne sait pas verrouiller (certains partages) : comme si nous étions seuls ; un disque plein, lui, se dit
            if not f:
                raise
        self.f, self.refus = f, 0
        return True

    def rendre(self):
        if os.name != 'nt':
            retirer(self.chemin)
        self.f.close()
        if os.name == 'nt':                                      # Windows ne retire pas un fichier encore ouvert ; pris par un autre entre-temps, il reste
            retirer(self.chemin)


def en_json(objet, **k):
    return json.dumps(objet, ensure_ascii=False, sort_keys=True, default=lambda o: o.item(), **k).encode('utf-8')


def sans_adresse(texte):
    """Ce texte, chaque adresse mail remplacée par RETIREE. Le relire ne change plus rien."""
    return ADRESSE.sub(RETIREE, texte) if texte and AROBASE.search(texte) else texte


def sans_numero(texte):
    """Ce texte, chaque numéro de téléphone (ou plusieurs à la suite) remplacé par NUMERO_RETIRE ; le mot qui l'annonce reste."""
    return NUMERO.sub(lambda m: m[0] if CODE.search(texte, max(0, m.start() - 99), m.start()) else (m['mot'] or m['appel'] or '') + NUMERO_RETIRE, texte) if texte else texte


def titre_montre(texte):
    """Un titre d'origine tel qu'une édition le montre : sans adresse mail ni numéro de téléphone. Relu, il ne change plus : ce qu'un premier passage découvre part au
    suivant (trois au plus : le temps reste proportionnel à la longueur, même sur un texte fait pour l'allonger)."""
    for _ in range(3):
        avant, texte = texte, sans_numero(sans_adresse(texte))
        if texte == avant:
            break
    return texte


def _nombre_ecrit(mot):
    if not ENTIER.fullmatch(mot):
        raise ValueError('entier refusé : ' + montre(mot, 40))
    return int(mot)


def court(octets):
    return hashlib.sha256(octets).digest()[:16]


def empreinte(octets):
    return court(octets).hex()


def empreinte_fichier(chemin):
    """SHA-256 entière d'un fichier."""
    h = hashlib.sha256()
    with open(chemin, 'rb') as f:
        for bloc in iter(lambda: f.read(1 << 20), b''):
            h.update(bloc)
    return h.hexdigest()


def ram_libre(systeme=os.name):
    """Octets de mémoire vive libres. Sans psutil : demandé à Windows ou à Linux ; ailleurs (macOS), la mémoire entière de la machine, faute de mieux."""
    try:
        import psutil
        return psutil.virtual_memory().available
    except ImportError:
        if systeme != 'nt':
            try:
                with open('/proc/meminfo', encoding='ascii') as f:
                    return next(int(l.split()[1]) * 1024 for l in f if l.startswith('MemAvailable:'))
            except (OSError, StopIteration):
                dire_une_fois('la mémoire libre ne se lit pas sur ce système sans psutil : je ne m\'arrêterai pas si elle vient à manquer (« pip install psutil » pour qu\'elle soit surveillée)')
                return os.sysconf('SC_PAGE_SIZE') * os.sysconf('SC_PHYS_PAGES')
        import ctypes

        class Etat(ctypes.Structure):
            _fields_ = [('dwLength', ctypes.c_ulong), ('dwMemoryLoad', ctypes.c_ulong), ('total', ctypes.c_ulonglong),
                        ('libre', ctypes.c_ulonglong), ('a', ctypes.c_ulonglong), ('b', ctypes.c_ulonglong),
                        ('c', ctypes.c_ulonglong), ('d', ctypes.c_ulonglong), ('e', ctypes.c_ulonglong)]
        e = Etat()
        e.dwLength = ctypes.sizeof(Etat)
        ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(e))
        return e.libre


def milliers(n):
    return '{:,}'.format(int(n)).replace(',', ' ')


def montre(texte, n=80):
    """Un texte venu d'ailleurs, montré sans danger : une ligne, sans signe de contrôle (ils effacent l'écran et y écrivent autre chose), court."""
    return ''.join(x if x.isprintable() else '?' for x in str(texte)[:n])


def phrase_du_disque(e):
    """Une erreur du disque, dite."""
    return 'il ne reste plus de place sur ce disque' if e.errno == errno.ENOSPC else 'le disque refuse (%s%s)' % (
        e.strerror or type(e).__name__, ' : ' + os.path.basename(str(e.filename)) if e.filename else '')


def arrete():
    """La personne a dit d'arrêter (Ctrl-C). Tout de suite : une demande encore en vol retiendrait le programme jusqu'à une minute."""
    note('arrêté ; la même commande reprendra')
    os._exit(130)


def erreur(texte, **k):
    raise SystemExit(json.dumps({'erreur': texte, **k}, ensure_ascii=False))


# ================================================================ ce qu'il faut sur la machine
BIBLIOTHEQUES = (('numpy', 'pyarrow', 'duckdb'), ('torch', 'transformers'))      # pour les liens ; en plus, pour moteur.py. PORTABLE.md dit les mêmes, un essai le contrôle
# Le modèle de langue se prend chez son auteur, et nulle part ailleurs : son site, et les renvois de ce site vers ses propres stockages.
MODELE_CHEZ = ('https://huggingface.co', ('huggingface.co', 'hf.co'))
MODELE_DE = ('intfloat (Liang Wang et ses coauteurs, « Multilingual E5 Text Embeddings »)', 'MIT')
# Cette version-là, sinon les nombres tirés d'un texte changent, et les réponses avec. {fichier: (octets, SHA-256)}
MODELE = ('intfloat/multilingual-e5-large', '3d7cfbdacd47fdda877c5cd8a79fbcc4f2a574f3', {
    'config.json': (690, 'e42d98d0c211928d788467aa951000391017f647c76ca8ce2ef6dd8d0c9ce5ca'),
    'model.safetensors': (2239611368, '020afdebf2762b29fcaf286629a96c3b3b65af241f6a08226b1cfee60a21def6'),
    'sentencepiece.bpe.model': (5069051, 'cfc8146abe2a0488e9e2a0c56de7952f7c11ab059eca145a0a727afce0db2865'),
    'special_tokens_map.json': (280, '06e405a36dfe4b9604f484f6a1e619af1a7f7d09e34a8555eb0b77b66318067f'),
    'tokenizer.json': (17082660, '62c24cdc13d4c9952d63718d6c9fa4c287974249e16b7ade6d5a85e7bbb75626'),
    'tokenizer_config.json': (418, 'efb5c0d09722e5fe59a462cd2a9976ee216d55b037597d997cd3fe833216da15')})


def nom_python():
    """Comment lancer ce Python-ci : « python », « python3 », ou son chemin entier si aucun des deux n'y mène."""
    ici = sys.executable or 'python'
    for nom in ('python', 'python3'):
        if os.path.normcase(shutil.which(nom) or '') == os.path.normcase(ici):
            return nom
    return '"%s"' % ici if ' ' in ici else ici


def manquantes(sens=False):
    """Les bibliothèques du guide qui ne sont pas là ; sens : celles de moteur.py aussi."""
    def la(nom):
        try:
            return importlib.util.find_spec(nom) is not None
        except (ImportError, ValueError):
            return False
    return [x for x in BIBLIOTHEQUES[0] + BIBLIOTHEQUES[1] * bool(sens) if not la(x)]


def comment_installer(noms):
    """La phrase qui nomme tout ce qui manque et dit comment le prendre. Ubuntu, Debian et d'autres refusent « pip install » dans leur Python : il faut un environnement à part."""
    noms, py = list(noms), nom_python()
    if sys.prefix == sys.base_prefix and os.path.exists(os.path.join(sysconfig.get_path('stdlib'), 'EXTERNALLY-MANAGED')):
        comment = '« %s -m venv ~/cosmos-venv », puis « ~/cosmos-venv/bin/python -m pip install %s ». Lancer ensuite les commandes avec ~/cosmos-venv/bin/python' % (py, ' '.join(noms))
    else:
        comment = '« %s -m pip install %s »' % (py, ' '.join(noms))
    sens = ' et '.join(x for x in noms if x in BIBLIOTHEQUES[1])
    pour = '. Pour moteur.py, qui cherche par le sens et par les mots, il faut %s ; liens_reels.py s\'en passe' % sens if sens else ''
    return 'il manque %s à ce Python (gratuit) : %s%s' % (', '.join(noms), comment, pour)


def phrase_manque(e, sens=False):
    """L'erreur e vient-elle d'une bibliothèque du guide qui manque ? La phrase qui les nomme toutes d'un coup, ou None."""
    if not isinstance(e, ModuleNotFoundError):
        return None
    noms = manquantes(sens or (e.name or '').split('.')[0] in BIBLIOTHEQUES[1])
    return comment_installer(noms) if noms else None


def bibliotheque_absente(e, sens=False):
    """Un programme s'arrête faute d'une bibliothèque : la phrase, ou l'erreur telle quelle si le guide ne la connaît pas."""
    phrase = phrase_manque(e, sens)
    if phrase is None:
        raise e
    raise SystemExit(phrase) from None


def dossier_du_modele():
    """Là où ce projet range ses modèles (brut/_modeles, sauf si HF_HOME dit autre chose), rangé comme le fait la bibliothèque du site : un modèle déjà pris sert."""
    import outils                                                # noqa: F401 (pose HF_HOME)
    cache = os.environ.get('HF_HUB_CACHE') or os.path.join(os.environ['HF_HOME'], 'hub')
    return os.path.join(os.path.expanduser(cache), 'models--' + MODELE[0].replace('/', '--'), 'snapshots', MODELE[1])


def _modele_absents(d):
    """Les fichiers du modèle qui manquent, ou n'ont pas leur taille."""
    return [f for f, (n, _) in MODELE[2].items() if taille_de(os.path.join(d, f)) != n]


def _modele_faux(d, relire=False):
    """Ceux qui ont leur taille et pas leur empreinte. Relire 2,3 Go prend des secondes : fait une fois, retenu dans modele.json à côté des éditions, et refait dès qu'un
    fichier a changé de taille ou de date."""
    absents, carnet = _modele_absents(d), os.path.join(EDITIONS, 'modele.json')
    la = [f for f in MODELE[2] if f not in absents]
    vu = {'dossier': d, 'fichiers': {f: [os.path.getsize(os.path.join(d, f)), os.stat(os.path.join(d, f)).st_mtime_ns, MODELE[2][f][1]] for f in la}}
    try:
        if not relire and lire_json(carnet) == vu:
            return []
    except (OSError, ValueError, RecursionError):
        pass
    faux = [f for f in la if empreinte_fichier(os.path.join(d, f)) != MODELE[2][f][1]]
    if not faux:
        try:
            ecrire(carnet, en_json(vu))
        except OSError:                                          # un dossier où l'on n'écrit pas : ce sera relu la fois d'après
            pass
    return faux


def modele_ici(nom=MODELE[0]):
    """Le dossier du modèle de langue sur cette machine, comparé à son empreinte ; s'il n'y est pas, ou abîmé, une phrase le dit (ValueError) : rien ne se télécharge d'ici. Un autre modèle que
    celui des éditions : son nom, tel quel."""
    if nom != MODELE[0]:
        return nom
    d = dossier_du_modele()
    try:
        absents = _modele_absents(d)
        faux = [] if absents else _modele_faux(d)
    except OSError as e:
        raise ValueError('le modèle de langue de cette machine ne se lit pas : %s' % phrase_du_disque(e)) from None
    if absents:
        raise ValueError('lire un texte demande un modèle de langue, absent de cette machine. Sans lui marchent liens_reels.py et tout ce qui part d\'un numéro (W…). '
                         'À la personne de décider si elle le prend (2,3 Go, gratuit) : « %s cosmos/portable.py modele ».' % nom_python())
    if faux:
        raise ValueError('le modèle de langue de cette machine est abîmé (%s) : il ne sert pas. À la personne de le réparer : « %s cosmos/portable.py modele ».' % (', '.join(faux), nom_python()))
    return d


def chez_un_agent():
    """Est-ce un agent qui lance ce programme ? Oui si le lanceur l'a dit (COSMOS_BAC), ou si la commande part d'un dossier de contrôle, wiki/brouillon/… ou wiki/essaim-…/… :
    la règle de nouveaute.py. Un agent ouvert à la main ailleurs ne se voit pas d'ici."""
    if os.environ.get('COSMOS_BAC'):
        return True
    try:
        r = os.path.normcase(os.path.relpath(os.path.realpath(os.getcwd()), os.path.realpath(os.path.dirname(ICI)))).split(os.sep)
    except (OSError, ValueError):                                # un autre disque
        return False
    return len(r) > 1 and r[0] == 'wiki' and (r[1] == 'brouillon' or r[1].startswith('essaim-'))


def prendre_le_modele():
    """Prend le modèle de langue chez son auteur s'il n'est pas déjà là. Chaque fichier est écrit sous un nom provisoire et ne prend le sien qu'une fois son empreinte
    contrôlée ; une coupure se reprend. Une commande de la personne : aucun programme ne l'appelle. Rend vrai si le modèle est bon."""
    if chez_un_agent():
        print('« modele » va en ligne et prend 2,3 Go : à la personne de lancer cette commande, pas à un agent. Rien n\'a été téléchargé.')
        return False
    d, dits = dossier_du_modele(), [0]
    try:
        os.makedirs(d, exist_ok=True)
        if taille_de(os.path.join(d, 'model.safetensors')):
            note('je compare à son empreinte le modèle déjà là')
        faux = _modele_faux(d, relire=True)
    except OSError as e:
        print('%s : rien n\'a été téléchargé' % phrase_du_disque(e))
        return False
    for f in faux:
        note('%s est abîmé : je le reprends' % f)
    a_prendre = sorted(((f, *MODELE[2][f]) for f in _modele_absents(d) + faux), key=lambda x: x[1])      # le plus petit d'abord : un refus du site se voit tout de suite
    poids = sum(n for _, n, _ in a_prendre)

    def avancee(recus):
        if recus * 10 // poids > dits[0]:
            dits[0] = recus * 10 // poids
            note('modèle de langue : %d %%' % (10 * dits[0]))
    if a_prendre:
        manque, place = sum(n - min(n, taille_de(os.path.join(d, f + '.recu'))) for f, n, _ in a_prendre), shutil.disk_usage(d).free
        if manque > place:
            print('il faut encore %.1f Go, il reste %.1f Go sur ce disque : rien de plus n\'a été téléchargé' % (manque / 1e9, place / 1e9))
            return False
        print('%s, de %s, licence déclarée : %s ; %.1f Go, une seule fois, dans %s' % (MODELE[0], MODELE_DE[0], MODELE_DE[1], poids / 1e9, d), flush=True)
        try:
            telecharger(Depot(MODELE_CHEZ[0] + '/%s/resolve/%s' % MODELE[:2], MODELE_CHEZ[1]), d, a_prendre, avancee, faux)
            faux = _modele_faux(d)                               # retenu : la première demande n'aura pas à le relire
        except (LectureImpossible, OSError) as e:
            print('le modèle n\'est pas là en entier : %s. Ce qui est arrivé est gardé, la même commande reprend.' % (
                phrase_du_disque(e) if isinstance(e, OSError) else json.loads(str(e))['erreur'].rstrip('.')))
            return False
        if faux:
            print('ce disque ne rend pas ce qu\'on y écrit : le modèle ne servira pas')
            return False
    print('modèle de langue prêt, empreintes bonnes. Pour l\'enlever, effacer %s' % os.path.dirname(os.path.dirname(d)))
    return True


AUCUNE = 'aucune édition installée : « %s cosmos/portable.py installer ADRESSE --empreinte EMPREINTE » (cosmos/PORTABLE.md)'
RIEN_ICI = 'aucune donnée du cosmos sur cette machine : installer l\'édition portable (cosmos/PORTABLE.md)'


def refait_la_carte(commande):
    """La phrase d'une commande qui refabrique la carte, sur une machine qui n'en a pas les données."""
    return '« %s » refait la carte : il faut les données complètes, qui ne sont pas sur cette machine. Pour interroger le cosmos, l\'édition portable suffit : cosmos/PORTABLE.md' % commande


class LectureImpossible(SystemExit):
    """Une panne : réseau, bloc abîmé, fichier absent, trop à lire de loin. Elle arrête tout ; il n'y a ni réponse ni preuve."""


class InstallationImpossible(Exception):
    """L'édition n'a pas pu être installée ; la phrase dit pourquoi. cause : « édition » (ce n'est pas celle attendue, ou elle est refusée), « place » (faut, reste : en
    octets), « déjà » (une autre édition porte ce nom), « panne » (réseau, fichier coupé ou abîmé : la même commande reprend), « demande ». jusqua : l'heure (en
    secondes, comme time.time()) avant laquelle rien ne sera redemandé à un dépôt qui a refusé ; None s'il n'a pas refusé."""

    def __init__(self, cause, texte, faut=0, reste=0, jusqua=None):
        super().__init__(texte)
        self.cause, self.faut, self.reste, self.jusqua = cause, faut, reste, jusqua


class DemandeFausse(ValueError):
    """Hors bornes, fichier inconnu, lecture trop longue : la faute est dans la demande, et elle est la même sur toute machine."""


def impossible(texte, **k):
    raise LectureImpossible(json.dumps({'erreur': texte, **k}, ensure_ascii=False))


# ================================================================ la racine
Table = collections.namedtuple('Table', 'nom index base nombre par_bloc blocs page debut champs')


class Racine:
    """racine.txt, lue sans rien croire : au premier défaut, ValueError."""

    def __init__(self, octets):
        self.octets, self.empreinte = octets, empreinte(octets)
        self.nom, self.lots, self.valeurs, self.fichiers, self.tables, self.pages = None, {}, {}, {}, {}, []
        lignes = octets.decode('utf-8').split('\n')
        if lignes[0] != ENTETE or lignes[-1] != '':
            raise ValueError('ce n\'est pas une édition du cosmos, ou elle est coupée, ou d\'une autre version (attendu : %s)' % ENTETE)
        for l in lignes[1:-1]:
            quoi, *m = l.split(' ')
            if quoi == 'nom' and len(m) == 1 and NOM.fullmatch(m[0]) and not self.nom:
                self.nom = m[0]
            elif quoi == 'lot' and len(m) == 1 and re.fullmatch('[a-z_]{1,20}', m[0]) and m[0] not in self.lots and len(self.lots) < LOTS_MAX:
                self.lots[m[0]] = len(self.fichiers) + 1         # numéro de sa table des blocs
            elif quoi == 'valeur' and len(m) == 2 and re.fullmatch('[A-Za-z0-9_]{1,40}', m[0]) and m[0] not in self.valeurs:
                self.valeurs[m[0]] = _nombre_ecrit(m[1])
            elif quoi == 'fichier' and self.lots and len(m) == 4 and m[0] == str(len(self.fichiers) + 1) and FICHIER.fullmatch(m[1]) and re.fullmatch('[0-9a-f]{64}', m[3]):
                self.fichiers[int(m[0])] = (m[1], _nombre_ecrit(m[2]), m[3])
            elif quoi == 'table' and self.lots and len(m) >= 8 and re.fullmatch('[a-z0-9_]{1,40}', m[0]) and m[0] not in self.tables and m[1] in ('0', '1'):
                champs = [tuple(c.split(':')) for c in m[7:]]
                if not all(len(c) in (2, 3) and c[1] in TYPES and (len(c) == 2 or c[1] != 'texte' and c[2] in ('ecarts', 'liste')) for c in champs):
                    raise ValueError('champ inconnu : ' + montre(l))
                if len({c[0] for c in champs}) != len(champs):
                    raise ValueError('deux champs du même nom : ' + montre(l))
                self.tables[m[0]] = x = Table(m[0], list(self.lots.values())[-1], m[1] == '1', *map(_nombre_ecrit, m[2:7]), champs)
                if largeur(champs) * x.par_bloc > BLOC_MAX:
                    raise ValueError('blocs trop gros : ' + montre(l))
                if x.par_bloc > 65536 and any(c[2:] == ('liste',) for c in champs):
                    raise ValueError('blocs trop longs pour une liste : ' + montre(l))
            elif quoi == 'page' and len(m) == 1 and re.fullmatch('[0-9a-f]{32}', m[0]):
                self.pages.append(bytes.fromhex(m[0]))
            else:
                raise ValueError('ligne refusée : ' + montre(l))
        if not self.nom or 'socle' not in self.lots or len({f[0] for f in self.fichiers.values()}) != len(self.fichiers):
            raise ValueError('racine incomplète')
        for x in self.tables.values():
            if not (x.par_bloc > 0 and x.blocs == -(-x.nombre // x.par_bloc) and 0 <= x.page and x.page - (-x.blocs // PAR_PAGE) <= len(self.pages)
                    and x.index in self.fichiers):
                raise ValueError('table impossible : ' + x.nom)

    def d_avant(self):
        """Cette édition, puis celles qu'elle était avant chaque lot ajouté."""
        yield self
        for lot in list(self.lots)[:0:-1]:
            yield Racine(self.octets[:self.octets.index(b'\nlot %s\n' % lot.encode()) + 1])

    def fichiers_de(self, table):
        """Numéros des fichiers d'une table."""
        return [k for k, (nom, _, _) in self.fichiers.items() if nom.rsplit('_', 1)[0] == table and k not in self.lots.values()]

    def dire(self):
        absents = [x.replace('_', ' ') for x in LOTS if x not in self.lots]
        return 'lots : %s%s' % (', '.join(self.lots).replace('_', ' '), ' (pas encore entière : il manque %s)' % ', '.join(absents) if absents else ' (entière)')

    def de_la_base(self):
        """Numéros des fichiers de la petite base."""
        return [k for k, (nom, _, _) in self.fichiers.items() if k in self.lots.values() or self.tables[nom.rsplit('_', 1)[0]].base]


# ================================================================ la porte : le disque, ou un dépôt de fichiers
class Depot:
    """Des plages d'octets d'un dépôt de fichiers en ligne (« Range »). Rien n'est envoyé que le nom du fichier et la plage voulue. Ce qu'il répond n'est jamais cru, ni
    montré tel quel, et ne peut ni retenir le programme sans fin, ni lui faire interroger la machine ou son réseau."""
    ICI = ('127.0.0.1', 'localhost')

    def __init__(self, adresse, chez=None, carnet=None):
        """chez : les seuls sites où lire, renvois compris (le modèle de langue) ; None : partout où le dépôt renvoie.
        carnet : le fichier où un refus est retenu d'un programme à l'autre ; None : refus.json, dans le dossier des éditions."""
        import threading
        self.chez, self.carnet, self.refuse, self.sans_carnet, self.servi, self.dit = chez, carnet or os.path.join(EDITIONS, 'refus.json'), None, False, 0, 0
        self.adresse, self.vers, self.fil, self.totaux = adresse.rstrip('/') + '/', {}, threading.local(), {}
        self.verrous, self.verrou, self.reprise, self.fils = collections.defaultdict(threading.Lock), threading.Lock(), 0, None
        self.rates, self.public, self.essai = {}, None, True     # rates : la dernière panne de chaque fichier ; public : le dépôt est sur internet, on l'a vu en s'y reliant
        self.essai = self._permise(self.adresse).scheme == 'http'

    # ---- un refus : retenu, sinon chaque programme lancé ensuite redemanderait
    def _refus(self):
        """{adresse d'un dépôt: {jusqua, texte, fois}} : le carnet, ou rien s'il ne se lit pas. fois : combien de refus de suite."""
        try:
            return {str(k): {'jusqua': float(v['jusqua']), 'texte': str(v['texte']), 'fois': int(v.get('fois', 1))} for k, v in lire_json(self.carnet).items()}
        except (OSError, ValueError, KeyError, TypeError, AttributeError, OverflowError):
            return {}

    @contextlib.contextmanager
    def _carnet_a_nous(self):
        """Le lire puis le réécrire sans qu'un autre programme le fasse entre les deux ; une seconde d'attente au plus, puis tant pis."""
        v, pris = Verrou(self.carnet + '.verrou'), False
        try:
            os.makedirs(os.path.dirname(self.carnet), exist_ok=True)
            for _ in range(20):
                pris = v.prendre()
                if pris:
                    break
                time.sleep(0.05)
        except OSError:
            pass
        try:
            yield
        finally:
            if pris:
                v.rendre()

    def _retenu(self):
        """Ce dépôt a dit non il y a peu, à ce programme ou à un autre : la même phrase, sans rien lui demander."""
        with self.verrou:                                        # pas pendant qu'un refus s'écrit : l'ancien carnet l'effacerait
            if not self.sans_carnet:
                self.refuse = self._refus().get(self.adresse) if os.path.exists(self.carnet) else None
            x = self.refuse
        if self._tient(x):
            self._dire_refus(x)

    @staticmethod
    def _tient(x, quand=None):
        """Ce refus-là vaut encore ; ou valait, à l'heure « quand »."""
        return bool(x) and 0 < x['jusqua'] - (time.time() if quand is None else quand) <= REFUS_MAX

    @staticmethod
    def _dire_refus(x):
        t = time.localtime(x['jusqua'] + 60)
        impossible('%s. Rien ne lui est redemandé avant le %s à %s' % (montre(x['texte'], 200), time.strftime('%d/%m', t), time.strftime('%H:%M', t)), jusqua=math.ceil(x['jusqua']))

    def _refuser(self, texte, duree, partie):
        """Le dépôt a dit non, à une demande partie à l'heure « partie » : retenu, puis dit. Il va trop vite à son goût : la première fois, le temps qu'il demande ; la deuxième
        de suite, une heure au moins ; la troisième, un jour. Une lecture réussie remet le compte à zéro."""
        with self.verrou, self._carnet_a_nous():
            tout, t = self._refus(), time.time()
            x = self.refuse if self.sans_carnet else tout.get(self.adresse)      # le carnet d'abord : un autre programme a pu y remettre le compte à zéro
            if not self._tient(x):                               # sinon une autre demande, partie en même temps, vient de le noter
                if x and partie < x['jusqua']:                   # partie avant la fin du refus d'avant : c'est le même, pas un de plus
                    fois = x['fois']
                else:
                    fois = 1 + (x['fois'] if x else self.servi < self.reprise)      # une attente déjà faite ici, pour rien, compte
                x = self.refuse = tout[self.adresse] = {'jusqua': t + min(REFUS_MAX, (duree, max(duree, REFUS), REFUS_MAX)[min(max(fois, 1), 3) - 1]), 'texte': texte, 'fois': fois}
                try:
                    ecrire(self.carnet, en_json({k: v for k, v in tout.items() if v['jusqua'] > t - 30 * 86_400}))
                except OSError:                                  # un dossier où l'on n'écrit pas : retenu par ce programme-ci seulement
                    self.sans_carnet = True
        self._dire_refus(x)

    def _accepte(self, partie):
        """Il répond de nouveau, à une demande partie à l'heure « partie » : le refus passé est oublié ; pas celui qu'une autre demande vient de recevoir, ni un refus plus
        jeune que cette demande."""
        vaut = lambda x: self._tient(x) or self._tient(x, partie)      # noqa: E731
        with self.verrou, self._carnet_a_nous():
            if vaut(self.refuse):
                return
            self.refuse, tout = None, self._refus()
            if self.adresse in tout and not vaut(tout.pop(self.adresse)):
                try:
                    ecrire(self.carnet, en_json(tout)) if tout else retirer(self.carnet)
                except OSError:
                    pass

    def _patience(self, texte):
        """La personne attend : une phrase par minute muette, quel que soit le nombre de demandes en vol."""
        with self.verrou:
            if time.monotonic() - self.dit < 0.9 * MUET:         # un peu moins : deux réveils ne tombent jamais juste
                return
            self.dit = time.monotonic()
        note(texte)

    # ---- où l'on va
    def _permise(self, url, venant_de='http:'):
        """https, partout. http seulement vers cette machine, quand le dépôt lui-même y est (un essai), et jamais à la suite d'un renvoi venu de https : un dépôt en
        ligne ne doit pas pouvoir faire interroger un programme de la machine qui le lit. Une adresse qui ne se lit pas n'est pas une adresse."""
        import ipaddress
        from urllib.parse import urlsplit
        try:
            u = urlsplit(url)
            hote, bon = u.hostname or '', u.port != 0 and url.isascii() and url.isprintable() and ' ' not in url
            if re.fullmatch('[0-9]+|0x[0-9a-f]*', hote.rstrip('.').rsplit('.', 1)[-1]):
                ipaddress.ip_address(hote)                       # « 2130706433 », « 127.1 » : des façons de cacher une adresse
        except ValueError:                                       # « https://[::1 », un port trop grand
            hote, bon = '', False
        if bon and u.scheme != 'https' and not (u.scheme == 'http' and hote in self.ICI and self.essai and venant_de.startswith('http:')):
            impossible('adresse refusée (https seulement) : ' + montre('%s://%s' % (u.scheme, hote)))
        if not bon or not hote:
            impossible('adresse refusée : elle ne se lit pas (accent, espace, ou port qui n\'existe pas)')
        if self.chez and not any(hote == x or hote.endswith('.' + x) for x in self.chez):
            impossible('adresse refusée (hors de %s) : %s' % (self.chez[0], montre(hote)))
        return u

    @staticmethod
    def _est_publique(hote):
        """Faux pour un nom ou une adresse de cette machine ou de son réseau local."""
        import ipaddress
        nom, reseau = hote.partition('%')[0].rstrip('.'), ipaddress.ip_network
        try:
            ip = ipaddress.ip_address(nom)
        except ValueError:
            return '.' in nom and not nom.endswith(('.localhost', '.local', '.internal', '.lan', '.home.arpa'))      # « localhost », « box », « nas.local »
        if ip.version == 6:                                      # une adresse IPv4 rangée dans une IPv6 : c'est elle que l'on juge
            dedans = ip.ipv4_mapped or ip.sixtofour or (ipaddress.IPv4Address(int(ip) & 0xffffffff) if ip in reseau('64:ff9b::/96') else None)
            if not dedans:
                return ip.is_global and ip in reseau('2000::/3')
            ip = dedans
        return ip.is_global and not ip.is_multicast or ip in reseau('198.18.0.0/15')      # celles-là : certains relais les donnent à tous les noms

    @staticmethod
    def _chez_elle(adresse):
        """Une IPv6 publique du même réseau que cette machine : un appareil de la maison. Rien n'est envoyé : le système dit seulement quelle adresse il prendrait pour y aller."""
        import ipaddress
        import socket
        try:
            ip = ipaddress.ip_address(adresse.partition('%')[0])
            if ip not in ipaddress.ip_network('2000::/3'):
                return False
            with socket.socket(socket.AF_INET6, socket.SOCK_DGRAM) as s:
                s.connect((str(ip), 443))
                return int(ipaddress.ip_address(s.getsockname()[0].partition('%')[0])) >> 64 == int(ip) >> 64
        except (OSError, ValueError):
            return False

    def _publique(self, hote):
        """Refuse un nom ou une adresse de cette machine ou de son réseau local : dans un renvoi, c'est le dépôt qui l'a choisi, pas la personne."""
        if not self._est_publique(hote) or ':' in hote and self._chez_elle(hote):
            impossible('adresse refusée : le dépôt renvoie vers cette machine ou son réseau local (%s)' % montre(hote))

    def _joindre(self, ou, delai=None, depuis=None, renvoi=True):
        """socket.create_connection, à ceci près : l'adresse contrôlée est celle où l'on va, pas le résultat d'une seconde recherche ; et l'on n'en essaie que huit, vingt
        secondes chacune. renvoi : faux pour le dépôt lui-même, que la personne a pu prendre chez elle ; mais s'il était d'abord sur internet, il y reste : son nom est à
        lui, il peut le faire mener ailleurs."""
        import socket
        if renvoi:
            self._publique(ou[0])
        adresses, faute, vol = [a[:2] for *_, a in socket.getaddrinfo(*ou, type=socket.SOCK_STREAM)[:8]], OSError('aucune adresse'), getattr(self.fil, 'vol', None)
        if renvoi or self.public:
            for a in adresses:
                self._publique(a[0])
        for a in adresses:
            if vol and vol['traine'].is_set():
                break
            try:
                s = socket.create_connection(a, min(delai or 20, 20), depuis)
            except OSError as e:
                faute = e
                continue
            s.settimeout(delai)
            if not renvoi and self.public is None:
                self.public = self._est_publique(a[0]) and not self._chez_elle(a[0])
            return s
        raise faute

    @staticmethod
    def _entrer(c):
        """HTTPSConnection.connect, à ceci près que la prise est connue avant la poignée de main : un site qui la fait traîner peut être coupé."""
        import http.client
        http.client.HTTPConnection.connect(c)
        c.sock = c._context.wrap_socket(c.sock, server_hostname=c._tunnel_host or c.host, do_handshake_on_connect=False)
        c.sock.do_handshake()                                    # le certificat et le nom sont contrôlés ici, comme toujours

    def _liaison(self, u):
        """Une liaison gardée ouverte par fil et par site ; passe par le relais du système s'il y en a un."""
        import base64
        import http.client
        import ssl
        from urllib.parse import unquote, urlsplit
        from urllib.request import getproxies, proxy_bypass
        liaisons = self.fil.__dict__.setdefault('liaisons', {})
        cle = (u.scheme, u.hostname, u.port)
        if cle not in liaisons:
            relais = None if u.scheme == 'http' or proxy_bypass(u.hostname) else getproxies().get('https')
            ailleurs = u.hostname != urlsplit(self.adresse).hostname      # un renvoi ; l'adresse du dépôt, elle, a été choisie par la personne
            if u.scheme == 'http':
                c = http.client.HTTPConnection(u.hostname, u.port, timeout=60)
            elif relais:
                r = urlsplit(relais if '//' in relais else '//' + relais)
                if ailleurs:                                     # c'est le relais qui cherche où mène un nom ; le reste se juge ici
                    self._publique(u.hostname)
                c = http.client.HTTPSConnection(r.hostname, r.port or 8080, timeout=60, context=ssl.create_default_context())
                c.set_tunnel(u.hostname, u.port or 443, {'Proxy-Authorization': 'Basic ' + base64.b64encode(
                    unquote('%s:%s' % (r.username, r.password or '')).encode()).decode()} if r.username else {})
            else:
                c = http.client.HTTPSConnection(u.hostname, u.port or 443, timeout=60, context=ssl.create_default_context())      # sans le port, « ::1 » se lirait de travers
                c._create_connection = self._joindre if ailleurs else functools.partial(self._joindre, renvoi=False)
            if u.scheme == 'https':
                c.connect = functools.partial(self._entrer, c)
            liaisons[cle] = c
        return liaisons, cle

    # ---- demander
    def _garder(self, vol, nom):
        """Dans un fil à part, le temps d'une demande : passé son temps, ou si une autre a déjà échoué, la prise est fermée, et celui qui attend dessus est réveillé. Les
        60 s de la liaison sont pour chaque octet : au compte-gouttes, elles ne finiraient jamais. D'ici là, la personne sait qu'on attend."""
        import socket
        pas, muet = min(1, MUET, DUREE), 0
        while not vol['fini'].wait(pas):
            vol['reste'] -= pas
            muet += pas
            if muet >= MUET and not vol['arret'].is_set():
                muet = 0
                self._patience('le dépôt est lent : %s arrive petit à petit, j\'attends encore' % nom)
            if vol['reste'] > 0 and not vol['arret'].is_set():
                continue
            vol['traine'].set()                                  # et l'on recommence au tour suivant : la prise n'était peut-être pas encore ouverte
            try:
                (vol['c'].sock or vol['c'].prise).shutdown(socket.SHUT_RDWR)
            except (AttributeError, OSError, ValueError):
                pass

    @staticmethod
    def _attente(dite):
        """Retry-After : des secondes, ou une date. None s'il ne dit rien qui se lise."""
        from email.utils import parsedate_to_datetime
        if re.fullmatch('[0-9]{1,7}', dite or ''):
            return int(dite)
        try:
            return max(0, math.ceil(parsedate_to_datetime(dite[:40]).timestamp() - time.time()))
        except (TypeError, ValueError, IndexError, OverflowError, OSError):
            return None

    def _demander(self, nom, a, b, connue, arret):
        """connue : (adresse de renvoi, quand) déjà donnée par le dépôt, ou None : la lui demander. Rend None si cette adresse a expiré. arret : posé quand une autre demande
        de la même vague a échoué ; celle-ci ne sert plus à rien."""
        self.fil.vol = vol = {'c': None, 'reste': DUREE + (b - a) / DEBIT_MIN, 'fini': threading.Event(), 'traine': threading.Event(), 'arret': arret}
        threading.Thread(target=self._garder, args=(vol, nom), daemon=True).start()
        try:
            return self._tours(nom, a, b, connue, vol)
        finally:
            vol['fini'].set()

    def _utile(self, vol, octets, debut):
        """Avant chaque tour : à quoi bon, si le dépôt vient de refuser, si une autre demande a échoué, ou si le temps de celle-ci est passé."""
        x = self.refuse                                          # lu une fois : une autre demande peut l'ôter
        if self._tient(x):
            self._dire_refus(x)
        if vol['traine'].is_set():
            impossible('dépôt injoignable (trop lent : %d octets demandés, pas finis en %d s) : aucune réponse, réessayer' % (octets, time.monotonic() - debut))
        if vol['arret'].is_set():
            impossible('demande abandonnée : une autre a échoué')

    def _tours(self, nom, a, b, connue, vol):
        from urllib.parse import urljoin
        depart, debut = self.adresse + nom, time.monotonic()
        url = connue[0] if connue else depart
        for _ in range(8):
            self._utile(vol, b - a, debut)
            while self.reprise > time.monotonic():               # le dépôt a demandé d'attendre : personne ne repart avant
                pause = min(1, max(0, self.reprise - time.monotonic()))      # une seconde à la fois : si une autre demande échoue, celle-ci n'attend plus
                vol['reste'] += pause                            # cette attente-là n'est pas de la lenteur
                time.sleep(pause)
                self._utile(vol, b - a, debut)
            envoyee, partie = time.monotonic(), time.time()
            u = self._permise(url)
            liaisons, cle = self._liaison(u)
            vol['c'] = liaisons[cle]
            try:
                liaisons[cle].request('GET', (u.path or '/') + ('?' + u.query if u.query else ''),
                                      headers={'Range': 'bytes=%d-%d' % (a, b - 1), 'Accept-Encoding': 'identity', 'User-Agent': CLIENT})
                liaisons[cle].prise = liaisons[cle].sock         # gardée ici : une réponse qui annonce la fin de la liaison l'ôte de son objet, et se lit encore
                r = liaisons[cle].getresponse()
                plage = re.fullmatch('bytes ([0-9]{1,18})-([0-9]{1,18})/([0-9]{1,18})', r.getheader('Content-Range') or '')
                if r.status == 206 and plage and (int(plage[1]), int(plage[2])) == (a, b - 1):
                    octets = r.read(b - a + 1)
                    if len(octets) != b - a:
                        raise OSError('réponse coupée')
                    self.totaux[nom], self.servi = int(plage[3]), time.monotonic()
                    if not connue:
                        self.vers[nom] = url, debut
                    if self.refuse:
                        self._accepte(partie)
                    return octets
                if r.status == 200 and self.chez and a == 0:     # un petit fichier peut venir entier : le site n'a pas tenu compte de la plage
                    octets = r.read(b + 1)
                    if len(octets) == b:
                        return octets
            except BaseException:
                liaisons.pop(cle).close()                        # liaison dans un état inconnu : la suivante repart de zéro
                self._utile(vol, b - a, debut)                   # coupée par nous : la raison
                raise
            finally:
                vol['c'] = None
            liaisons.pop(cle).close()
            if r.status in (301, 302, 303, 307, 308) and r.getheader('Location'):
                venant_de, url = url, urljoin(url, r.getheader('Location'))
                self._permise(url, venant_de)
            elif r.status in (401, 403, 410) and connue and url == connue[0] != depart:
                return None                                      # expirée plus tôt que prévu
            elif r.status == 416 or r.status == 206 and plage and int(plage[3]) < b:
                impossible('il manque la fin de %s dans ce dépôt' % nom)
            elif r.status == 206:
                impossible('ce dépôt ne sait pas servir un morceau de fichier : il en envoie un autre que celui demandé')
            elif r.status == 200:
                impossible('ce dépôt ne sait pas servir un morceau de fichier : ' + ('une page est venue à la place de ' + nom if self.chez else 'télécharger l\'édition entière'))
            elif r.status in (429, 503):
                pause = self._attente(r.getheader('Retry-After'))
                with self.verrou:                                # une seule attente, celle qu'il demande, la même pour toutes les demandes en vol
                    if not self.reprise and not self.refuse and pause is not None and pause <= ATTENTE:      # déjà refusé il y a peu : pas une attente de plus
                        self.reprise = time.monotonic() + pause
                    if envoyee < self.reprise:
                        continue
                self._refuser('le dépôt demande d\'attendre (%d%s) : réessayer plus tard%s' % (r.status, ', %d s' % pause if pause else '', '' if self.chez else ', ou télécharger l\'édition entière'),
                              REFUS if pause is None else pause, partie)
            elif r.status >= 500:
                raise OSError('réponse %d' % r.status)
            elif r.status in (401, 403):
                dite = r.getheader('Retry-After') or ''          # certains disent aussi « 403 » à qui va trop vite, avec le temps à attendre
                self._refuser('le dépôt refuse %s (réponse %d)' % (nom, r.status), int(dite) if re.fullmatch('[0-9]{1,7}', dite) else REFUS_MAX, partie)
            else:
                impossible('le dépôt refuse %s (réponse %d)%s' % (nom, r.status, '' if r.status != 404 else
                           ' : l\'adresse est fausse, ou l\'édition n\'est pas encore publiée' if nom == 'racine.txt' else ' : ce fichier n\'y est pas' if self.chez else ' : il manque un fichier à l\'édition de ce dépôt'))
        impossible('trop de renvois pour ' + nom)

    def plage(self, nom, a, b, arret=None):
        import http.client
        arret = arret or threading.Event()
        for essai in range(3):
            self._retenu()
            try:
                v = self.vers.get(nom)
                octets = self._demander(nom, a, b, v, arret) if v and time.monotonic() - v[1] <= RENVOI else None
                if octets is None:                               # pas d'adresse de renvoi, ou expirée : demandée une fois, pas seize
                    ratee = self.rates.get(nom)
                    with self.verrous[nom]:
                        neuve = self.vers.get(nom)
                        if neuve is None or neuve is v:
                            if self.rates.get(nom) is not ratee:      # une autre vient d'échouer en la demandant : le même échec pour toutes, plutôt que seize attentes à la file
                                raise self.rates[nom]
                            self.vers.pop(nom, None)
                            try:
                                return self._demander(nom, a, b, None, arret)
                            except (OSError, http.client.HTTPException) as e:
                                self.rates[nom] = e
                                raise
                    octets = self._demander(nom, a, b, neuve, arret)
                    if octets is None:
                        raise OSError('adresse déjà expirée')
                return octets
            except (OSError, http.client.HTTPException) as e:    # le texte d'une HTTPException est celui du dépôt : il n'est pas montré
                raison = '%s : %s' % (type(e).__name__, montre(e, 100)) if isinstance(e, OSError) else 'il répond autre chose que du HTTP'
                if isinstance(e, TimeoutError):
                    self._patience('le dépôt ne répond pas (essai %d sur 3), j\'attends encore' % (essai + 1))
                time.sleep(0.2 * 4 ** essai)
            except ValueError as e:                              # la même réponse referait la même faute
                raison = 'réponse illisible, %s' % type(e).__name__
                break
        impossible('dépôt injoignable (%s) : aucune réponse, réessayer' % raison)

    def plages(self, voulues):
        """[(nom, a, b)] -> leurs octets ; une plage par demande, EN_VOL demandes à la fois, sur des liaisons gardées ouvertes. Au premier refus, celles qui ne sont pas
        parties ne partent pas, et celles qui sont en vol sont coupées."""
        from concurrent.futures import FIRST_EXCEPTION, ThreadPoolExecutor, wait
        self.fils = self.fils or ThreadPoolExecutor(EN_VOL)
        self.dit = time.monotonic()
        arret = threading.Event()
        demandes = [self.fils.submit(self.plage, *x, arret) for x in voulues]
        reste = demandes
        try:
            while reste:
                finies, reste = wait(reste, 1, FIRST_EXCEPTION)  # une seconde : sous Windows, Ctrl-C n'est entendu qu'entre deux attentes
                for x in finies:
                    x.result()
                if reste:
                    self._patience('le dépôt est lent : %d morceaux arrivés sur %d, j\'attends encore' % (len(demandes) - len(reste), len(demandes)))
        finally:
            arret.set()
            for x in demandes:
                x.cancel()
        return [x.result() for x in demandes]

    def taille(self, nom):
        self.plage(nom, 0, 1)
        return self.totaux[nom]


class Dossier:
    """Le même dépôt, déjà sur un disque."""

    def __init__(self, dossier):
        self.dossier = dossier

    def _chemin(self, nom):
        f = os.path.join(self.dossier, nom)
        if not os.path.isfile(f):
            impossible('il manque %s dans %s' % (nom, self.dossier))
        return f

    def plage(self, nom, a, b):
        with open(self._chemin(nom), 'rb') as f:
            f.seek(a)
            return f.read(b - a)

    def plages(self, voulues):
        return [self.plage(*x) for x in voulues]

    def taille(self, nom):
        return os.path.getsize(self._chemin(nom))


class Cache:
    """Les blocs déjà venus de loin, dans un fichier SQLite. Un cache impossible à écrire ne sert pas, c'est tout ; un cache abîmé est retiré, et refait."""

    def __init__(self, chemin):
        import sqlite3
        self.faute, self.b, self.verrou, self.chemin = sqlite3.Error, None, threading.Lock(), chemin
        self._ouvrir()
        if self.b is None and not os.path.exists(chemin):        # il était illisible, il vient d'être retiré : un neuf
            self._ouvrir()

    def _ouvrir(self):
        import sqlite3
        try:
            self.b = sqlite3.connect(self.chemin, timeout=30, check_same_thread=False)      # plusieurs fils peuvent s'en servir : un à la fois, sous le verrou
            for x in ('PRAGMA journal_mode=WAL', 'PRAGMA synchronous=NORMAL',
                      'CREATE TABLE IF NOT EXISTS blocs (ordre INTEGER PRIMARY KEY, fichier INTEGER, debut INTEGER, octets BLOB, UNIQUE (fichier, debut))'):
                self.b.execute(x)
        except self.faute as e:
            self._sans(e)

    def _sans(self, e):
        import sqlite3
        abime = type(e) is sqlite3.DatabaseError                 # le fichier lui-même (pas un disque plein, ni un verrou) : retiré, sinon il ne servirait plus jamais
        note('cache %s : chaque bloc sera redemandé' % ('abîmé, je le refais' if abime else 'inutilisable (%s)' % e))
        with self.verrou:
            b, self.b = self.b, None
            if b and abime:
                try:
                    b.close()
                except sqlite3.Error:
                    pass
                for x in ('-wal', '-shm', ''):
                    retirer(self.chemin + x)

    def lire(self, f, a):
        try:
            with self.verrou:
                r = self.b and self.b.execute('SELECT octets FROM blocs WHERE fichier = ? AND debut = ?', (f, a)).fetchone()
            return r and r[0]
        except self.faute as e:
            self._sans(e)

    @contextlib.contextmanager
    def _a_ecrire(self):
        """La base, à soi le temps d'une écriture ; None si un autre fil vient de la mettre de côté."""
        try:
            with self.verrou, self.b or contextlib.nullcontext():
                yield self.b
        except self.faute as e:
            self._sans(e)

    def garder(self, blocs):
        with self._a_ecrire() as b:
            if b:
                b.executemany('INSERT OR REPLACE INTO blocs (fichier, debut, octets) VALUES (?, ?, ?)', blocs)
                pages, vides, page = (b.execute('PRAGMA ' + x).fetchone()[0] for x in ('page_count', 'freelist_count', 'page_size'))
                if (pages - vides) * page > CACHE_MAX:           # plein : le quart le plus ancien s'en va, sa place resservira
                    a, z = b.execute('SELECT min(ordre), max(ordre) FROM blocs').fetchone()
                    b.execute('DELETE FROM blocs WHERE ordre <= ?', (a + (z - a) // 4,))

    def oublier(self, f, a):
        with self._a_ecrire() as b:
            if b:
                b.execute('DELETE FROM blocs WHERE fichier = ? AND debut = ?', (f, a))


class Source:
    """LA porte. Un fichier présent est lu sur le disque ; un fichier absent est lu par plages dans le dépôt (origine.json), avec un cache."""

    def __init__(self, dossier, fichiers):
        self.dossier, self.fichiers, self.vues, self.recus, self.annoncees, self.lu, self.plages = dossier, fichiers, {}, {}, {}, 0, 0
        f = os.path.join(dossier, 'origine.json')
        self.depot, self.cache = Depot(lire_json(f)['adresse'], carnet=os.path.join(os.path.dirname(os.path.abspath(dossier)), 'refus.json')) if os.path.exists(f) else None, None
        self.compte = collections.Counter()                      # lectures et octets rendus ; octets, demandes et vagues au loin

    def lire(self, fichier, debut, longueur):
        vue = self._vue(fichier)
        if vue is None:
            if (fichier, debut, longueur) not in self.recus:
                self.prevoir([(fichier, debut, longueur)])
            octets = self.recus.pop((fichier, debut, longueur))
            self._compter(self.annoncees.pop((fichier, debut, longueur), 0))
        else:
            octets = vue[debut:debut + longueur]
        self.compte.update(lectures=1, octets=longueur)
        return octets

    def annoncer(self, lectures, justes=None):
        """Comme prevoir, pour des lectures qui n'auront peut-être jamais lieu : ne rate jamais, ne compte pas dans la limite tant que rien n'est lu, et
        ne fait rien si l'annonce est démesurée."""
        loin = {x for x in lectures if self._vue(x[0]) is None and x not in self.recus}
        if sum(x[2] for x in loin) + sum(len(self.recus[x]) for x in self.annoncees) > PREVU_MAX:
            return
        lu, avant = self.lu, self.compte['octets_loin']
        try:
            self.prevoir(loin, justes)
        except LectureImpossible:                                # la vraie lecture dira la panne, si elle dure
            pass
        finally:
            self.lu = lu                                         # la limite de la demande ne juge que ce qui est lu
        self.annoncees.update({x: x[2] if self.compte['octets_loin'] > avant else 0 for x in loin if x in self.recus})

    def prevoir(self, lectures, justes=None):
        """Va chercher en une vague ce que le disque et le cache n'ont pas. justes : {lecture: empreinte} ; un bloc faux n'entre pas dans le cache, et ceux qui y étaient
        déjà sont redemandés ensemble. Celui qui lit compare encore : ici, on ne fait que trier."""
        bon = lambda x, o: not justes or x not in justes or court(o) == justes[x]      # noqa: E731
        loin = sorted({x for x in lectures if self._vue(x[0]) is None and x not in self.recus})
        if not loin:
            return
        self.cache = self.cache or Cache(os.path.join(self.dossier, 'cache.sqlite'))
        for f, a, n in loin:
            o = self.cache.lire(f, a)
            if o is not None and len(o) == n and bon((f, a, n), o):
                self.recus[f, a, n] = o
        loin = [x for x in loin if x not in self.recus]
        if loin:
            neufs = self._vague(loin)
            self.cache.garder([(x[0], x[1], o) for x, o in neufs.items() if bon(x, o)])
            self.recus.update(neufs)

    def oublier(self, fichier, debut):
        """Ces octets étaient faux : ils seront redemandés."""
        if self.cache:
            self.cache.oublier(fichier, debut)

    def de_loin(self, fichier):
        return self._vue(fichier) is None

    def prendre(self, fichiers):
        """Des fichiers que la demande lit en entier : mis sur le disque une fois pour toutes, sans compter dans la limite."""
        loin = [k for k in fichiers if self.de_loin(k)]
        if loin:
            try:
                telecharger(self.depot, self.dossier, [self.fichiers[k] for k in loin])
            except OSError as e:
                impossible('%s : aucune réponse. Il faut pouvoir écrire dans le dossier de l\'édition.' % phrase_du_disque(e))
            for k in loin:
                del self.vues[k]

    def _vue(self, fichier):
        import mmap
        if fichier not in self.vues:
            nom, octets, _ = self.fichiers[fichier]
            chemin, vue = os.path.join(self.dossier, nom), None
            if os.path.exists(chemin):
                with open(chemin, 'rb') as f:
                    if os.fstat(f.fileno()).st_size != octets:
                        impossible('%s n\'a pas la taille que dit la racine : « python cosmos/portable.py verifier », puis « installer »' % nom)
                    vue = memoryview(mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ)) if octets else memoryview(b'')
            elif not self.depot:
                impossible('édition incomplète : il manque %s, et le dépôt d\'origine n\'est pas connu' % nom)
            self.vues[fichier] = vue
        return self.vues[fichier]

    def _compter(self, poids):
        if self.lu + poids > LECTURE_MAX:
            impossible('cette demande lirait plus de %d Mo dans le dépôt (%d Mo à cette étape) : il faut l\'édition complète sur le disque '
                       '(COSMOS_LECTURE_MAX_MO=N pour lire quand même)' % (LECTURE_MAX / 1e6, (self.lu + poids) / 1e6), pas_a_distance=True)
        self.lu += poids

    def _vague(self, voulus):
        """{lecture: octets} : les blocs voisins partent ensemble, plusieurs demandes à la fois."""
        plages = []
        for x in voulus:
            f, a, b = x[0], x[1], x[1] + x[2]
            if plages and plages[-1][0] == f and a - plages[-1][2] <= ECART and b - plages[-1][1] <= PLAGE_MAX:
                plages[-1][2] = max(b, plages[-1][2])
                plages[-1][3].append(x)
            else:
                plages.append([f, a, b, [x]])
        poids = sum(b - a for _, a, b, _ in plages)
        self._compter(poids)
        self.compte.update(octets_loin=poids, demandes_loin=len(plages), vagues=1)
        self.plages += len(plages)
        if self.plages > DEMANDES_DITES >= self.plages - len(plages):
            note('cette demande fait plus de %d lectures dans le dépôt' % DEMANDES_DITES)
        recus = self.depot.plages([(self.fichiers[f][0], a, b) for f, a, b, _ in plages])
        return {x: o[x[1] - a:x[1] - a + x[2]] for (_, a, _, dedans), o in zip(plages, recus) for x in dedans}


# ================================================================ les blocs
def largeur(champs):
    """Octets d'une ligne dans un bloc décomprimé, au plus ; pour un texte, sa longueur seule."""
    return sum(TYPES[type_] + 2 * (code == ['liste']) for _, type_, *code in champs)


def plafond(champs, n):
    """Octets d'un bloc de n lignes une fois décomprimé, au plus."""
    return n * largeur(champs) + 4 * len(champs) + BLOC_MAX * any(type_ == 'texte' for _, type_, *_ in champs)


def coder(champs, colonnes):
    """Un bloc : ses champs l'un après l'autre, puis DEFLATE."""
    import numpy as np

    def plans(x, o):
        return np.ascontiguousarray(x, dtype='<u%d' % o).view(np.uint8).reshape(len(x), o).T.tobytes()
    ecarts = lambda x: np.concatenate([x[:1], x[1:] - x[:-1]])
    brut = []
    for (_, type_, *code), x in zip(champs, colonnes):
        if type_ == 'texte':
            brut += [plans(np.array([0 if y is None else len(y) + 1 for y in x], dtype=np.uint32), 4), b''.join(y for y in x if y)]
        else:
            x = np.asarray(x).astype('<u%d' % TYPES[type_])
            if code == ['liste']:
                valeurs, place = np.unique(x, return_inverse=True)
                brut += [len(valeurs).to_bytes(4, 'little'), plans(ecarts(valeurs), TYPES[type_]), plans(place, 2)]
            else:
                brut.append(plans(ecarts(x) if code else x, TYPES[type_]))
    brut, c = b''.join(brut), zlib.compressobj(9, zlib.DEFLATED, -15, 9)
    if len(brut) > plafond(champs, len(colonnes[0])):
        raise ValueError('bloc trop gros, aucun lecteur ne l\'ouvrirait : moins de lignes par bloc')
    return c.compress(brut) + c.flush()


def decoder(champs, n, octets):
    """Les colonnes d'un bloc de n lignes : des tableaux d'entiers ; pour un texte, (octets + 1 de chacun, les textes bout à bout)."""
    import numpy as np
    d, au_plus, a, out = zlib.decompressobj(-15), plafond(champs, n), 0, []
    try:
        brut = d.decompress(octets, au_plus + 1)
    except zlib.error:
        impossible('bloc mal formé : il ne se décomprime pas')
    if len(brut) > au_plus:
        impossible('bloc mal formé : plus de %d octets une fois décomprimé, et ses champs n\'en annoncent pas autant' % au_plus)
    if not d.eof or d.unused_data:
        impossible('bloc mal formé : coupé, ou suivi d\'autre chose')

    def lire(n, o):
        nonlocal a
        a += n * o
        if a > len(brut):
            impossible('bloc mal formé : %d octets, et il en faut plus' % len(brut))
        return np.frombuffer(brut, np.uint8, n * o, a - n * o).reshape(o, n).T.copy().view('<u%d' % o).ravel()
    for _, type_, *code in champs:
        o = TYPES[type_]
        if code == ['liste']:
            valeurs = lire(int(lire(1, 4)[0]), o)
            place = lire(n, 2)
            if len(valeurs) == 0 or place.max() >= len(valeurs):
                impossible('bloc mal formé : une place hors de sa liste')
            out.append(np.cumsum(valeurs, dtype=valeurs.dtype)[place])
            continue
        x = lire(n, o)
        if type_ == 'texte':
            n_octets = np.maximum(x.astype(np.int64) - 1, 0)
            z = a + int(n_octets.sum())
            premiers = np.frombuffer(brut, np.uint8)[a + (np.cumsum(n_octets) - n_octets)[n_octets > 0]] if z <= len(brut) else np.zeros(0, np.uint8)
            try:
                brut[a:z].decode('utf-8')
                juste = not (premiers & 0xC0 == 0x80).any()      # ni l'ensemble, ni une coupure entre deux textes au milieu d'un signe
            except UnicodeDecodeError:
                juste = False
            if not juste:
                impossible('bloc mal formé : un texte n\'est pas de l\'UTF-8')
            out.append((x, brut[a:z]))
            a = z
        else:
            out.append(np.cumsum(x, dtype=x.dtype) if code else x)
    if a != len(brut):
        impossible('bloc mal formé : %d octets, et ses champs n\'en font pas autant' % len(brut))
    return out


def poids_bloc(colonnes):
    return sum(c.nbytes if hasattr(c, 'nbytes') else c[0].nbytes + len(c[1]) for c in colonnes)

FLOTTANTS = {'eleve_mots': ('valeur', '<f4'), 'groupes_vecteurs': ('axe', '<f4'), 'groupes_voisins': ('ressemblance', '<f2')}      # ces entiers-là se relisent comme des nombres à virgule
VIRGULE_MAX = 1e6                              # leur valeur absolue, au plus : au-delà, un calcul finirait en « pas un nombre »


def controler_annonces(racine):
    """Une racine de quelques Ko peut écrire « quatre milliards de lignes ». Avant que rien ne se fabrique d'après un nombre, il est comparé à la taille des fichiers : la table des
    blocs tient dans le sien, une page ne sert qu'une fois, et une table n'annonce pas plus de lignes que ses fichiers n'en peuvent rendre."""
    octets, pages, index = collections.Counter(), 0, set(racine.lots.values())
    for k, (nom, n, _) in racine.fichiers.items():
        if k not in index:
            octets[nom.rsplit('_', 1)[0]] += n
    for t in racine.tables.values():
        p = -(-t.blocs // PAR_PAGE)
        pages += p
        if pages > len(racine.pages) or p and t.debut + 12 * p + 20 * t.blocs > racine.fichiers[t.index][1]:
            impossible('édition refusée : « %s » annonce %s blocs, et la table des blocs ne les a pas' % (t.nom, milliers(t.blocs)))
        if t.nombre * sum(2 if code == ['liste'] else TYPES[type_] for _, type_, *code in t.champs) > GONFLE * octets[t.nom]:
            impossible('édition refusée : « %s » annonce %s lignes, et ses fichiers n\'en contiennent pas autant' % (t.nom, milliers(t.nombre)))


def controler_forme(racine, lots, noms=None):
    """Les tables de ces lots (ceux que l'édition a) sont-elles celles de FORME, avec ces champs et ce nombre de lignes ? Sinon, refus. noms : combien « themes.json » en porte (None : pas
    encore lu). -> ({table: [(place du champ, son nom, la règle, la table visée, sa limite)]}, que « Lecteur » contrôle dans ce qu'il lit ; {table: la colonne
    de « notions_nombres » dont la somme fait ses lignes})."""
    V, T, regles, sommes = racine.valeurs, racine.tables, {}, {}
    refuser = lambda texte, *a: impossible('édition refusée : ' + texte % a)
    lots = [x for x in lots if x in racine.lots]
    for x in ' '.join(VALEURS.get(x, '') for x in lots).split():
        if x not in V or x in ('publications', 'notions', 'axes', 'groupes_proches') and not V[x] or x == 'themes' and V[x] > V['notions']:
            refuser('il lui faut la valeur « %s »', x)
    dates = [x[1:] for x in V if re.fullmatch('N[0-9]{4}', x)]

    def table(x):
        return T[x] if x in T else refuser('il manque la table « %s »', x)

    def combien(x):
        if x == 'K':
            return table('proches').nombre // V['publications']
        return int(x) if x.isdigit() else table(x[1:]).nombre if x[0] == '#' else table(x[:-1]).blocs if x[-1] == '/' else V[x]
    for l in FORME.strip().split('\n'):
        lot, x, lignes, *champs = l.split(' ')
        modele, peut_manquer, avec = x.partition('?')
        if lot not in lots:
            continue
        champs = [y for c in champs for y in ([c.replace('[8]', str(i)) for i in range(8)] if '[8]' in c else [c])]
        champs = [c.replace('AAAA', Y) for par_an, s in ((k, list(s)) for k, s in itertools.groupby(champs, lambda c: 'AAAA' in c)) for Y in (dates if par_an else ['']) for c in s]
        for Y in dates if 'AAAA' in modele else ['']:
            nom = modele.replace('AAAA', Y)
            if peut_manquer and nom not in T and (not avec or avec not in T):
                continue
            t, lus = table(nom), [re.fullmatch(r'(\w+):(\w+?)(?:(>>|>|~)(.+?))?(\^=?|<=?|\+)?', c).groups() for c in champs]
            if [c[:2] for c in t.champs] != [c[:2] for c in lus]:
                refuser('« %s » n\'a pas les champs attendus', nom)
            par, _, reste = lignes.rpartition('*')
            par, (reste, _, un) = combien(par) if par else 1, reste.partition('+')
            if lignes[0] == '=':
                sommes[nom] = lignes[1:].replace('AAAA', Y)
            elif lignes != '-' and t.nombre != par * combien(reste) + int(un or 0) or par < 1 or t.par_bloc % par or t.nombre < 2 * any(c[2] == '>>' for c in lus):
                refuser('« %s » n\'a pas le nombre de lignes attendu', nom)
            for i, (champ, _, regle, cible, ordre) in enumerate(lus):
                if FLOTTANTS.get(nom, '')[:1] == (champ,):
                    regles.setdefault(nom, []).append((i, champ, 'virgule', FLOTTANTS[nom][1], 0))
                if ordre:
                    regles.setdefault(nom, []).append((i, champ, ordre, '', 0))
                if regle and (cible != 'noms' or noms is not None):
                    n = noms if cible == 'noms' else combien(cible if cible.isdigit() or cible[-1] == '/' else '#' + cible.rstrip('?'))
                    regles.setdefault(nom, []).append((i, champ, par if regle == '~' else '?' if cible[-1] == '?' else regle, cible.rstrip('?/'), n))
    return regles, sommes


class Ordres:
    """La table « ordres », lue comme {(date ou 'tout', notion): ses places}. forts : {date ou 'tout': combien de lignes a chaque notion}. Tout reste en tableaux : autant
    d'objets Python que de lignes prendraient vingt fois leur place."""

    def __init__(self, date, notion, place, forts):
        import numpy as np
        cles, place = date.astype(np.int64) << 32 | notion, place.astype(np.int64)
        self.cles, debuts, nombre = np.unique(cles, return_index=True, return_counts=True) if len(cles) else [np.zeros(0, np.int64)] * 3
        self.debuts, self.places = np.concatenate([[0], np.cumsum(nombre)]), place[np.argsort(cles, kind='stable')]
        bon = np.array_equal(place[np.lexsort((place, cles))], np.arange(len(place)) - np.repeat(self.debuts[:-1], nombre))      # 0, 1, 2… pour chaque notion
        for d in np.unique(self.cles >> 32).tolist():
            ici = self.cles >> 32 == d
            bon = bon and (d or 'tout') in forts and np.array_equal(forts[d or 'tout'][self.cles[ici] & 0xFFFFFFFF], nombre[ici])
        if not bon:
            impossible('édition refusée : « ordres », champ « place » : ce n\'est pas un ordre des lignes d\'une notion')

    def _ou(self, date, x):
        cle = (0 if date == 'tout' else date) << 32 | x
        i = int(self.cles.searchsorted(cle))
        return i if i < len(self.cles) and self.cles[i] == cle else None

    def __contains__(self, k):
        return self._ou(*k) is not None

    def __getitem__(self, k):
        i = self._ou(*k)
        return self.places[self.debuts[i]:self.debuts[i + 1]]


def controler_base(lecteur):
    """Ce qu'« Edition » et « Porte » contrôlent en s'ouvrant, une fois, par ce même code : la forme du socle, puis ce que dit sa base. Une édition dont la base
    ment est refusée avant toute demande. -> (les colonnes de « notions_nombres », les places de « ordres »)."""
    import numpy as np
    r = lecteur.racine
    regles, sommes = controler_forme(r, ('socle',))
    lecteur.poser(regles)
    t = {k: v.astype(np.int64) for k, v in lecteur.entiere('notions_nombres').items()}
    if 'notions_sommes' in r.tables:                             # la même chose dite deux fois : si les deux ne s'accordent pas, un autre lecteur répondrait autrement
        s, par = lecteur.entiere('notions_sommes'), r.tables['notions_nombres'].par_bloc
        if list(s) != _sommees(t) or not all(np.array_equal(v.astype(np.int64), _sommes(t[k], par)) for k, v in s.items()):
            impossible('édition refusée : « notions_sommes » ne dit pas la même chose que « notions_nombres »')
    for table, c in sommes.items():
        if int(t[c].sum()) != r.tables[table].nombre:
            impossible('édition refusée : « %s » n\'a pas le nombre de lignes qu\'annonce « notions_nombres »' % table)
    for Y in [''] + [k[1:] for k in t if re.fullmatch('n[0-9]{4}', k)]:
        if ((t['deg' + Y] > 0) | (t['forts' + Y] > 0))[t['n' + Y] == 0].any():
            impossible('édition refusée : « notions_nombres », champ « n%s » : une notion sans publication a un voisin' % Y)
    o = lecteur.entiere('ordres')
    return t, Ordres(o['date'], o['notion'], o['place'], {int(c[5:]) if c[5:] else 'tout': v for c, v in t.items() if c.startswith('forts')})


def controler_groupes(racine, g):
    if g['n'].astype('i8').sum() != racine.valeurs['publications'] or (g['nq'] > g['n']).any():
        impossible('édition refusée : « groupes » ne compte pas les publications qu\'elle range')


def _jour(texte):
    """« 2026-12-24 » -> 20261224 ; None si ce n'est pas une date."""
    try:
        return int(time.strftime('%Y%m%d', time.strptime(texte, '%Y-%m-%d'))) if re.fullmatch('[0-9]{4}-[0-9]{2}-[0-9]{2}', texte or '') else None
    except ValueError:
        return None


def controler_sources(racine, s, origine=None):
    """La table « sources » s'accorde-t-elle avec la racine et avec « moissons » ? origine : la source de chaque fiche, quand elles sont toutes lues."""
    import numpy as np
    if not {'cle', 'admise', 'dedans', 'dehors', 'nom', 'licence', 'adresse', 'lue', 'phrase', 'mention', 'raison'} <= set(s) or 'publications' not in racine.valeurs:
        impossible('édition refusée : il manque un champ à « sources », ou le nombre de publications à la racine')
    V, admise, dedans, dehors = racine.valeurs, s['admise'] == 1, s['dedans'].astype('i8'), s['dehors'].astype('i8')
    x = {k: v.to_pylist() for k, v in s.items() if k not in ('admise', 'dedans', 'dehors')}
    if not x['cle'] or x['cle'][0] != 'openalex' or None in x['cle'] or len(set(x['cle'])) != len(x['cle']):
        impossible('édition refusée : « sources », champ « cle » : OpenAlex d\'abord, puis chaque source une seule fois')
    if dedans[~admise].any() or not admise[0]:
        impossible('édition refusée : « sources » : des fiches d\'une source qui n\'est pas admise')
    if not all(all(x[k][i] for k in ('nom', 'licence', 'adresse', 'lue', 'phrase')) for i in np.flatnonzero(admise)):
        impossible('édition refusée : « sources » : une source admise sans sa licence')
    if (int(dedans[0]), int(dehors[0]), int(dedans[1:].sum())) != (V['publications'], 0, racine.tables['moissons'].nombre if 'moissons' in racine.tables else 0):
        impossible('édition refusée : « sources » ne compte pas les fiches de cette édition')
    if [V.get(k) for k in ('fiches_dehors', 'sources_dehors', 'openalex_cc0_lue')] != [int(dehors.sum()), int((~admise).sum()), _jour(x['lue'][0])] or not _jour(x['lue'][0]) or 'liste_des_sources' not in V:
        impossible('édition refusée : « sources » ne dit pas la même chose que la racine')
    if origine is not None and not np.array_equal(np.bincount(origine, minlength=len(dedans)), np.append(0, dedans[1:])):
        impossible('édition refusée : « moissons_origine », champ « source » : ce ne sont pas les fiches que compte « sources »')


def noms_des_themes(octets):
    """La liste « noms » du petit fichier themes.json."""
    try:
        noms = json.loads(octets)['noms']
        if isinstance(noms, list) and noms and all(x is None or isinstance(x, str) for x in noms):
            return noms
    except (ValueError, KeyError, TypeError, RecursionError):
        pass
    impossible('édition refusée : themes.json est illisible')


def vagues(t):
    """Les blocs d'une table, 64 à la fois au plus, et 64 Mo environ."""
    pas = max(1, min(64, 64_000_000 // (t.par_bloc * largeur(t.champs))))
    return (range(a, min(a + pas, t.blocs)) for a in range(0, t.blocs, pas))


def controler_tout(lecteur, presente):
    """Toutes les règles de FORME, sur tous les blocs de toutes les tables dont les fichiers sont là (presente(table)) : ce qu'une demande ne contrôle que dans
    les blocs qu'elle lit. -> combien de blocs."""
    import numpy as np
    r, L, n, noms = lecteur.racine, lecteur, 0, None
    t, _ = controler_base(L)
    if 'sens' in r.lots:
        controler_forme(r, ('sens',))
        x = L.entiere('pieces')
        a, ou = 0, x['nom'].to_pylist()
        for nom, octets in zip(ou, x['octets'].tolist()):
            if nom == 'themes.json':
                noms = len(noms_des_themes(L.entiere('pieces_octets')['octet'][a:a + octets].tobytes()))
            a += octets
        controler_groupes(r, L.entiere('groupes'))
        if 'sources' in r.tables:
            controler_sources(r, L.entiere('sources'), L.entiere('moissons_origine')['source'] if 'moissons_origine' in r.tables and presente('moissons_origine') else None)
    regles, sommes = controler_forme(r, LOTS, noms)
    L.poser(regles)

    def debuts(nom):
        """La première ligne de chaque liste de cette table, dans l'ordre, par paquets."""
        if nom in sommes:
            yield np.cumsum(np.concatenate([[0], t[sommes[nom]]]))
        else:
            d = r.tables[next(k for k, l in L.regles.items() if any(x[2:4] == ('>>', nom) for x in l))]
            for v in vagues(d):
                yield np.concatenate([x[0] for _, x in sorted(L.lire([(d.nom, v)])[0].items())]).astype(np.int64)
    for nom in filter(presente, sorted(r.tables, key=lambda x: not any(y[2] == '>>' for y in L.regles.get(x, ())))):      # les débuts d'abord : ils servent ensuite
        x = r.tables[nom]
        for v in vagues(x):
            a, lus = v.start, L.lire([(nom, v)])[0]
            n += len(lus)
            L.trace.clear()
            for i, champ, regle, _, _ in L.regles.get(nom, ()):
                if regle not in ('>>', '<', '<=', '^', '^='):
                    continue
                if a == 0:
                    fin, listes, faites = np.zeros(0, '<u%d' % TYPES[x.champs[i][1]]), debuts(nom) if regle[0] == '^' else None, np.zeros(0, np.int64)
                y = np.concatenate([fin] + [lus[b][i] for b in sorted(lus)])      # la dernière valeur d'avant, puis celles-ci
                ici = a * x.par_bloc - len(fin)
                if listes:                                       # le numéro de liste de chaque ligne : combien de listes ont commencé jusqu'à elle
                    while not len(faites) or faites[-1] < ici + len(y):
                        z = next(listes, None)
                        if z is None:
                            break
                        faites = np.unique(np.concatenate([faites, z]))      # une liste vide commence où commence la suivante : un seul début suffit
                    L.croissante(nom, y, np.searchsorted(faites, np.arange(ici, ici + len(y)), side='right'))
                    faites = faites[max(np.searchsorted(faites, ici + len(y) - 1, side='right') - 1, 0):]
                elif not (y[1:] > y[:-1] if regle == '<' else y[1:] >= y[:-1]).all():
                    impossible('édition refusée : « %s », champ « %s » : la table n\'est pas croissante' % (nom, champ))
                fin = y[-1:]
    return n


class Lecteur:
    """Les tables d'une édition. Chaque lecture annonce tous ses blocs à la porte, les compare à leur empreinte, et en garde la trace."""

    def __init__(self, dossier, racine=None):
        self.racine = racine or lire_racine(dossier)
        controler_annonces(self.racine)
        self.tables, self.source = self.racine.tables, Source(dossier, self.racine.fichiers)
        self.pages, self.decodes, self.poids, self.trace = {}, collections.OrderedDict(), 0, set()
        self.regles = {}                                         # voir controler_forme ; vide pour la porte, qui ne rend que des octets

    def poser(self, regles):
        """Ces règles, à partir de maintenant ; un bloc déjà lu sous d'autres règles sera relu, donc contrôlé."""
        for x in [x for x in self.decodes if regles.get(x[0]) != self.regles.get(x[0])]:
            self.poids -= poids_bloc(self.decodes.pop(x))
        self.regles = regles

    def _controler(self, t, b, colonnes):
        """Un bloc à la bonne empreinte peut venir d'une édition qui ment. Chaque valeur qui désigne une ligne d'une autre table doit y être."""
        import numpy as np
        for i, champ, regle, cible, n in self.regles.get(t.nom, ()):
            x = colonnes[i]
            if regle in ('^', '^='):                             # l'ordre dans une liste : voir « croissante »
                continue
            if regle == 'virgule':
                if not (np.abs(x.view(cible).astype(np.float64)) <= VIRGULE_MAX).all():      # « pas un nombre » n'est jamais plus petit
                    impossible('édition refusée : « %s », champ « %s » : ce n\'est pas un nombre, ou il est trop grand' % (t.nom, champ))
                continue
            if regle == '+':
                if not x.all():
                    impossible('édition refusée : « %s », champ « %s » : une valeur nulle' % (t.nom, champ))
                continue
            if regle in ('<', '<='):
                if not ((x[1:] > x[:-1]) if regle == '<' else (x[1:] >= x[:-1])).all():
                    impossible('édition refusée : « %s », champ « %s » : la table n\'est pas croissante' % (t.nom, champ))
                continue
            if regle == '>>':                                    # des débuts : jamais décroissants, de 0 à la fin de la table visée
                bon = x[-1] <= n and (x[1:] >= x[:-1]).all() and (b > 0 or x[0] == 0) and (b < t.blocs - 1 or x[-1] == n)
            elif regle == '>':
                bon = x.max() < n
            elif regle == '?':                                   # le plus grand nombre du type : aucune
                bon = (x[x != np.iinfo(x.dtype).max] < n).all()
            else:                                                # regle : combien de voisins par publication
                bon = rangs_des_voisins(x, regle, b * t.par_bloc // regle if t.nom == 'proches' else None).max() < n
            if not bon:
                impossible('édition refusée : « %s », champ « %s » : une valeur sort de « %s »' % (t.nom, champ, {'noms': 'themes.json', '8': '0 à 7', '2': '0 ou 1'}.get(cible, cible)))

    def croissante(self, table, x, liste=None):
        """x : des lignes de suite, dans le champ de cette table qui doit croître dans chaque liste ; liste : à quelle liste est chacune (None : une seule)."""
        for _, champ, regle, _, _ in self.regles.get(table, ()):
            if regle in ('^', '^='):
                bon = x[1:] > x[:-1] if regle == '^' else x[1:] >= x[:-1]
                if not (bon if liste is None else bon | (liste[1:] != liste[:-1])).all():
                    impossible('édition refusée : « %s », champ « %s » : une liste n\'est pas croissante' % (table, champ))

    def _juste(self, voulus):
        """[(fichier, début, longueur, empreinte)] -> octets vérifiés."""
        self.source.prevoir([x[:3] for x in voulus], {x[:3]: x[3] for x in voulus})
        out = []
        for f, a, n, e in voulus:
            o = self.source.lire(f, a, n)
            if court(o) != e and self.source.de_loin(f):         # cache abîmé, ou réponse fausse : une seconde chance, pas deux
                self.source.oublier(f, a)
                self.source.prevoir([(f, a, n)], {(f, a, n): e})
                o = self.source.lire(f, a, n)
            if court(o) != e:
                self.source.oublier(f, a)
                impossible('bloc différent de celui de l\'édition (%s, octets %d à %d) : aucune réponse. %s' % (
                    self.racine.fichiers[f][0], a, a + n, 'Le dépôt a changé, ou la liaison l\'a abîmé.' if self.source.de_loin(f) else
                    'Fichier abîmé : « python cosmos/portable.py verifier », puis « installer ».'))
            out.append(o)
        return out

    def _page(self, t, p):
        """Où est la page p de la table t."""
        blocs = min(PAR_PAGE, t.blocs - p * PAR_PAGE)
        return t.index, t.debut + p * (12 + 20 * PAR_PAGE), 12 + 20 * blocs, self.racine.pages[t.page + p]

    def retenir(self, cle, o):
        """Une page vérifiée : (table, numéro de page) -> fichier, bornes des blocs, leurs empreintes. Elle aussi peut mentir : ses blocs sont dans un fichier de sa
        table, et n'en dépassent pas la fin."""
        import numpy as np
        n = (len(o) - 12) // 20
        tailles, f, debut = np.frombuffer(o, '<u4', n, 12).astype(np.int64), int.from_bytes(o[:4], 'little'), int.from_bytes(o[4:12], 'little')
        if f not in self.racine.fichiers_de(cle[0]) or debut + int(tailles.sum()) > self.racine.fichiers[f][1]:
            impossible('édition refusée : « %s » : la table des blocs désigne des octets qui ne sont pas à elle' % cle[0])
        self.pages[cle] = (f, np.concatenate([[0], np.cumsum(tailles)]) + debut, bytes(o[12 + 4 * n:]))

    def _ou(self, voulus):
        """[(table, bloc)] -> [(fichier, début, longueur, empreinte)]."""
        manque_ = sorted({(t, b // PAR_PAGE) for t, b in voulus} - self.pages.keys())
        for cle, o in zip(manque_, self._juste([self._page(self.tables[t], p) for t, p in manque_])):
            self.retenir(cle, o)
        out = []
        for t, b in voulus:
            f, bornes, e = self.pages[t, b // PAR_PAGE]
            i = b % PAR_PAGE
            out.append((f, int(bornes[i]), int(bornes[i + 1] - bornes[i]), e[16 * i:16 * i + 16]))
        return out

    def lire(self, demandes):
        """[(table, blocs)] -> [{bloc: ses colonnes}], en une vague (deux s'il faut d'abord lire où sont les blocs)."""
        voulus = sorted({(t, int(b)) for t, blocs in demandes for b in blocs})
        self.trace.update(x for x in voulus if not self.tables[x[0]].base)
        lus = {x: self.decodes[x] for x in voulus if x in self.decodes}
        manque_, avant = [x for x in voulus if x not in lus], self.poids
        for x, o in zip(manque_, self._juste(self._ou(manque_)) if manque_ else []):
            t = self.tables[x[0]]
            c = decoder(t.champs, min(t.par_bloc, t.nombre - x[1] * t.par_bloc), o)
            self._controler(t, x[1], c)
            lus[x] = self.decodes[x] = c
            self.poids += poids_bloc(c)
            if self.poids - avant > LUS_MAX:
                impossible('cette lecture remplirait la mémoire (plus de %.1f Go) : aucune réponse' % (LUS_MAX / 1e9))
        while self.poids > MEMOIRE_BLOCS and self.decodes:
            self.poids -= poids_bloc(self.decodes.popitem(last=False)[1])
        return [{int(b): lus[t, int(b)] for b in blocs} for t, blocs in demandes]

    def prevoir(self, demandes):
        """[(table, blocs)] : ils vont servir ; une seule vague."""
        ou = self._ou(sorted({(t, int(b)) for t, blocs in demandes for b in blocs} - self.decodes.keys()))
        self.source.prevoir([x[:3] for x in ou], {x[:3]: x[3] for x in ou})

    def plages(self, demandes):
        """[(table, [(a, b)])] -> [[colonnes des lignes a à b]], en une vague. Champs entiers seulement."""
        import numpy as np
        suites = [[range(a // self.tables[t].par_bloc, -(-b // self.tables[t].par_bloc)) if b > a else range(0) for a, b in l] for t, l in demandes]
        lus, out = self.lire([(t, sorted({k for r in s for k in r})) for (t, _), s in zip(demandes, suites)]), []
        for (t, l), s, blocs in zip(demandes, suites, lus):
            v, champs = self.tables[t].par_bloc, self.tables[t].champs
            out.append([[np.concatenate([blocs[k][c][max(a - k * v, 0):b - k * v] for k in r] or [np.zeros(0, '<u%d' % TYPES[champs[c][1]])])
                         for c in range(len(champs))] for (a, b), r in zip(l, s)])
            for x in out[-1] if any(regle in ('^', '^=') for _, _, regle, _, _ in self.regles.get(t, ())) else ():
                self.croissante(t, x[0])                         # chaque plage est la liste entière d'une notion
        return out

    def choisies(self, demandes):
        """[(table, lignes croissantes)] -> [colonnes de ces lignes], en une vague. Champs entiers seulement."""
        import numpy as np
        demandes = [(t, np.asarray(i, dtype=np.int64)) for t, i in demandes]
        lus, out = self.lire([(t, np.unique(i // self.tables[t].par_bloc)) for t, i in demandes]), []
        for (t, i), blocs in zip(demandes, lus):
            v, champs = self.tables[t].par_bloc, self.tables[t].champs
            r = [np.zeros(len(i), '<u%d' % TYPES[c[1]]) for c in champs]
            b = i // v
            coupes = np.flatnonzero(np.concatenate([[True], b[1:] != b[:-1]])).tolist() if len(i) else []
            for a, z in zip(coupes, coupes[1:] + [len(i)]):
                for c in range(len(champs)):
                    r[c][a:z] = blocs[int(b[a])][c][i[a:z] - int(b[a]) * v]
            out.append(r)
        return out

    def textes(self, table, lignes, champ=0):
        """Les textes de ces lignes, en octets (None : rien)."""
        import numpy as np
        v = self.tables[table].par_bloc
        blocs, out = self.lire([(table, sorted({r // v for r in lignes}))])[0], []
        for r in lignes:
            l, brut = blocs[r // v][champ]
            fin = int(np.maximum(l[:r % v + 1].astype(np.int64) - 1, 0).sum())
            n = int(l[r % v]) - 1
            out.append(None if n < 0 else bytes(brut[fin - n:fin]))
        return out

    def entiere(self, table):
        """{champ: colonne entière} d'une table ; un texte devient un tableau arrow."""
        import numpy as np
        import pyarrow as pa
        t = self.tables[table]
        if t.nombre * sum(TYPES[c[1]] for c in t.champs) > ENTIERE_MAX:
            impossible('« %s » remplirait la mémoire (plus de %.1f Go) : aucune réponse' % (table, ENTIERE_MAX / 1e9))
        blocs, out = self.lire([(table, range(t.blocs))])[0], {}
        for c, (nom, type_, *_) in enumerate(t.champs):
            if type_ != 'texte':
                out[nom] = np.concatenate([blocs[b][c] for b in range(t.blocs)] or [np.zeros(0, '<u%d' % TYPES[type_])])
                continue
            morceaux = []
            for b in range(t.blocs):
                l, brut = blocs[b][c]
                fin = np.concatenate([[0], np.cumsum(np.maximum(l.astype(np.int64) - 1, 0))])
                morceaux.append(pa.LargeStringArray.from_buffers(len(l), pa.py_buffer(fin), pa.py_buffer(brut), pa.py_buffer(np.packbits(l > 0, bitorder='little'))))
            out[nom] = pa.concat_arrays(morceaux) if morceaux else pa.array([], pa.large_string())
        return out

    def lectures(self):
        """Les blocs qu'il a fallu lire depuis le dernier « self.trace.clear() » : [(fichier, début, longueur, empreinte)], triés. Ni la base ni la table des
        blocs n'y sont : la façon de chercher un bloc ne change donc pas la preuve."""
        return [(f, a, n, e.hex()) for f, a, n, e in sorted(self._ou(sorted(self.trace)))]


class Porte:
    """L'édition vue par un programme enfermé (le noyau) : trois entrées, et rien d'autre.

    lire(fichier, début, longueur) -> octets ; taille(fichier) -> octets ; prevoir([(fichier, début, longueur)…]) -> rien, et ne change aucune réponse.
    Le fichier 0 est racine.txt : elle donne aux autres leur numéro, leur taille et leur nom. N'importe quelle plage se demande ; ce qui est rendu
    est toujours pris dans des blocs ou des pages entiers, comparés à leur empreinte tels qu'ils sont rangés, avant toute décompression.
    Deux fautes : LectureImpossible (une panne : l'hôte arrête le programme, sans réponse ni preuve) et DemandeFausse (la même partout)."""

    def __init__(self, dossier, racine=None):
        self.lecteur = Lecteur(dossier, racine)
        self.racine = r = self.lecteur.racine
        controler_base(self.lecteur)                             # comme Edition : un programme ne tourne pas sur une édition dont la base ment
        self.lecteur.decodes.clear()
        self.lecteur.poids = 0
        self.empreinte = r.empreinte                             # celle des octets de la racine réellement lue
        self.index = {k: sorted((t.debut + p * (12 + 20 * PAR_PAGE), t.nom, p) for t in r.tables.values() if t.index == k for p in range(-(-t.blocs // PAR_PAGE)))
                      for k in r.lots.values()}
        self.table = {k: nom.rsplit('_', 1)[0] for k, (nom, _, _) in r.fichiers.items() if k not in self.index}
        self.dites = {k for k, t in self.table.items() if not r.tables[t].base}          # fichiers dont les blocs entrent dans la trace
        self.connues = {}
        self.recommencer()

    def recommencer(self):
        """Un nouveau lancement : trace vide, limite entière, annonces oubliées."""
        s = self.lecteur.source
        s.lu, s.plages, self.trace, self.gardes, self.poids = 0, 0, set(), collections.OrderedDict(), 0
        for x in s.annoncees:
            s.recus.pop(x, None)
        s.annoncees.clear()

    def taille(self, fichier):
        if fichier == 0:
            return len(self.racine.octets)
        if fichier not in self.racine.fichiers:
            raise DemandeFausse('fichier inconnu : %s' % fichier)
        return self.racine.fichiers[fichier][1]

    def _demande(self, fichier, debut, longueur):
        if not (0 <= debut and 0 <= longueur <= LIRE_MAX and debut + longueur <= self.taille(fichier)):
            raise DemandeFausse('hors bornes : fichier %d, début %d, longueur %d (%d octets, %d au plus à la fois)' % (fichier, debut, longueur, self.taille(fichier), LIRE_MAX))

    def _page(self, t, p, chercher):
        """La page p de la table t : fichier et bornes de ses blocs ; None si on ne la connaît pas et qu'il ne faut pas la chercher."""
        if (t, p) not in self.connues:
            if not chercher:
                return None
            self._garder([self.lecteur._page(self.racine.tables[t], p)])
        return self.connues[t, p]

    def _morceaux(self, f, a, b, chercher=True):
        """Les blocs (ou les pages) entiers qui couvrent les octets a à b du fichier f ; None si leur place n'est pas encore connue."""
        import numpy as np
        if f in self.index:
            l = self.index[f]
            i = bisect.bisect_right(l, (a, '\uffff', 0)) - 1
            return [self.lecteur._page(self.racine.tables[t], p) for d, t, p in l[i:] if d < b]
        t, out = self.table[f], []
        n = -(-self.racine.tables[t].blocs // PAR_PAGE)
        p = next((q for (u, q), x in self.connues.items() if u == t and x[0] == f and x[1][0] <= a < x[1][-1]), None)
        if p is None:                                            # les pages d'une table se suivent, fichier après fichier : dichotomie
            if not chercher:
                return None
            p, z = 0, n
            while z - p > 1:
                m = (p + z) // 2
                x = self._page(t, m, True)
                p, z = (m, z) if (x[0], int(x[1][0])) <= (f, a) else (p, m)
        while p < n:
            x = self._page(t, p, chercher)
            if x is None:
                return None
            if x[0] != f or x[1][0] >= b:
                break
            for i in range(max(int(np.searchsorted(x[1], a, side='right')) - 1, 0), len(x[1]) - 1):
                if x[1][i] >= b:
                    break
                out.append((f, int(x[1][i]), int(x[1][i + 1] - x[1][i]), x[2][16 * i:16 * i + 16]))
            p += 1
        return out

    def _garder(self, morceaux):
        """Lit, vérifie, note dans la trace et garde en mémoire."""
        neufs = [x for x in morceaux if x[:2] not in self.gardes]
        for x, o in zip(neufs, self.lecteur._juste(neufs) if neufs else []):
            self.gardes[x[:2]] = bytes(o)
            self.poids += len(o)
            if x[0] in self.index:
                _, t, p = next(y for y in self.index[x[0]] if y[0] == x[1])
                self.lecteur.retenir((t, p), self.gardes[x[:2]])
                self.connues[t, p] = self.lecteur.pages[t, p]
        self.trace.update(x for x in morceaux if x[0] in self.dites)
        return [self.gardes[x[:2]] for x in morceaux]

    def lire(self, fichier, debut, longueur):
        self._demande(fichier, debut, longueur)
        if fichier == 0 or longueur == 0:
            return self.racine.octets[debut:debut + longueur] if fichier == 0 else b''
        m = self._morceaux(fichier, debut, debut + longueur)
        o = b''.join(self._garder(m))[debut - m[0][1]:][:longueur] if m and m[0][1] <= debut and all(x[1] + x[2] == y[1] for x, y in zip(m, m[1:])) else b''
        if len(o) != longueur:
            impossible('la table des blocs ne couvre pas cette plage (fichier %d, début %d)' % (fichier, debut))
        while self.poids > MEMOIRE_BLOCS:
            self.poids -= len(self.gardes.popitem(last=False)[1])
        return o

    def prevoir(self, lectures):
        voulus = {}
        for f, a, n in lectures[:10_000]:
            try:
                self._demande(f, a, n)
            except DemandeFausse:
                continue                                         # la vraie lecture le dira
            if f and n:
                voulus.update({x[:3]: x[3] for x in self._morceaux(f, a, a + n, chercher=False) or () if x[:2] not in self.gardes})
        self.lecteur.source.annoncer(voulus, voulus)

    def lectures(self):
        """Les blocs lus depuis « recommencer », comme Lecteur.lectures : ni la base, ni la table des blocs. Pour liste_lectures."""
        return [(f, a, n, e.hex()) for f, a, n, e in sorted(self.trace)]


# ================================================================ les éditions installées
def lire_racine(dossier):
    """La racine d'une édition (un dossier), ou une phrase d'erreur."""
    try:
        with open(os.path.join(dossier, 'racine.txt'), 'rb') as f:
            return Racine(f.read())
    except (ValueError, OSError) as e:
        impossible('édition illisible (%s) : %s' % (dossier, e if isinstance(e, ValueError) else 'racine.txt absente'))


def manque(dossier, racine):
    """Les fichiers qui ne sont pas sur le disque, et ceux qui n'ont pas la bonne taille."""
    absents, faux = [], []
    for nom, octets, _ in racine.fichiers.values():
        f = os.path.join(dossier, nom)
        if not os.path.exists(f):
            absents.append(nom)
        elif os.path.getsize(f) != octets:
            faux.append(nom)
    return absents, faux


def editions():
    """Les dossiers des éditions installées, celle de COSMOS_PORTABLE d'abord. (Une édition en cours de construction n'en est pas une, même déjà lisible.)"""
    d = [os.path.abspath(x) for x in [os.environ.get('COSMOS_PORTABLE')] if x]
    d += [x for y in (sorted(os.listdir(EDITIONS)) if os.path.isdir(EDITIONS) else []) if NOM.fullmatch(y) and (x := os.path.join(EDITIONS, y)) not in d]
    return [x for x in d if os.path.exists(os.path.join(x, 'racine.txt'))]


# ================================================================ répondre : liens_reels.Graphe sur une édition
class _ParDate(dict):
    """{'tout' ou une année: valeur}, faite à la première lecture ; une année sans graphe figé est refusée."""

    def __init__(self, faire, dates):
        super().__init__()
        self.faire, self.dates = faire, dates

    def __missing__(self, Y):
        if Y not in self.dates:
            erreur('pas dans cette édition : le graphe n\'est figé qu\'à ces dates : %s' % ', '.join(str(y) for y in self.dates if y != 'tout'),
                   pas_dans_cette_edition=True)
        self[Y] = x = self.faire(Y)
        return x


class _Squelette:
    """Les voisins les plus forts : t[notion] une ligne, t[tableau] plusieurs ; i = 0 : les voisins, i = 1 : leurs publications communes."""

    def __init__(self, G, Y, i=0):
        self.G, self.Y, self.i, self.vide = G, Y, i, 0 if i else int(G.LR.VIDE)

    def __getitem__(self, x):
        import numpy as np
        out = np.full(np.shape(x) + (self.G.K,), self.vide, dtype=np.uint32)
        lignes = self.G.voisins_forts(np.ravel(x).tolist(), self.Y)
        for sortie, l in zip(out if np.ndim(x) else [out], lignes):
            sortie[:len(l[self.i])] = l[self.i]
        return out


def force(LR, cpt, N, x, v, n):
    """Force des liens x–v, comme le squelette de liens_reels : G = n·ln(n / attendu), attendu = nx·nv/N."""
    import numpy as np
    n = n.astype(np.float64)
    return n * LR._ln(n / (np.asarray(cpt[x], dtype=np.float64) * cpt[v].astype(np.float64) / N))


def _sommees(colonnes):
    """Les colonnes de « notions_nombres » qui comptent les lignes d'une autre table."""
    return [k for k in colonnes if k in ('n', 'deg', 'liens') or k.startswith('forts')]


def _sommes(x, par):
    """Pour chaque bloc de par notions : la somme de x pour toutes les notions d'avant."""
    import numpy as np
    x = np.asarray(x).astype(np.int64)
    return np.concatenate([[0], np.cumsum(np.add.reduceat(x, np.arange(0, len(x), par)))[:-1]])


class Edition:
    """Mêmes méthodes que liens_reels.Graphe, mêmes réponses. (« ouvrir » la marie à Graphe, qui garde le reste.)"""

    def __init__(self, dossier, racine=None):
        import numpy as np
        self.lecteur, self.dossier = Lecteur(dossier, racine), dossier
        r = self.racine = self.lecteur.racine
        self.source, self.nom, V = self.lecteur.source, r.nom, r.valeurs
        absents, faux = manque(dossier, r)
        if faux or (absents and not self.source.depot):
            impossible('édition incomplète ou abîmée (%s) : relancer « python cosmos/portable.py installer »' % ', '.join((faux or absents)[:3]))
        self.t, self._ordres = controler_base(self.lecteur)
        self.NT, self.NN, self.N, self.K = V['themes'], V['notions'], float(V['publications']), V['voisins_forts']
        self.dates = [int(x[1:]) for x in V if re.fullmatch('N[0-9]{4}', x)]
        self.NY = {Y: float(V['N%d' % Y]) for Y in self.dates}
        self.edition = 'édition portable « %s » : %s notions, %s publications ; %s' % (self.nom, milliers(self.NN), milliers(self.N), r.dire())
        if self.K > 256 or any(len(x) and x.max() > self.K for c, x in self.t.items() if c.startswith('forts')):      # « place » tient sur un octet
            impossible('édition refusée : la valeur « voisins_forts » ne va pas avec « notions_nombres »')
        self.cpt, self.deg = self.t['n'], self.t['deg']
        self.cptY = {Y: self.t['n%d' % Y] for Y in self.dates}
        self.degY = _ParDate(lambda Y: self.t['deg%d' % Y], self.dates)
        self.sq, self.sq_n = _ParDate(lambda Y: _Squelette(self, Y), ['tout'] + self.dates), _Squelette(self, 'tout', 1)
        x = {k: v.to_pylist() for k, v in self.lecteur.entiere('themes').items()}
        self.themes = [[cle, {'nom': n, 'sous_champ': s, 'champ': c, 'domaine': d}] for cle, n, s, c, d in zip(*(x[k] for k in ('cle', 'nom', 'sous_champ', 'champ', 'domaine')))]
        self.debuts, self._noeuds, self._premiers, self.avertissements, self.demande = {}, None, None, [], []

    @property
    def demande(self):
        return self._demande

    @demande.setter
    def demande(self, d):
        """Une nouvelle demande commence : rien de la précédente ne reste, donc la même demande lit toujours les mêmes blocs."""
        self._demande, self.lignes, self.fortes, self.source.lu, self.source.plages = d, {}, {}, 0, 0
        self.lecteur.trace.clear()

    def suite(self, d):
        self._demande = d

    # ---------------- lectures
    def _bornes(self, colonne, xs):
        """Lignes de chaque notion dans une table où elles sont bout à bout ; colonne : leur nombre par notion."""
        import numpy as np
        if colonne not in self.debuts:
            self.debuts[colonne] = np.concatenate([[0], np.cumsum(self.t[colonne])])
        d = self.debuts[colonne]
        return [(int(d[x]), int(d[x + 1])) for x in xs]

    def places(self, x):
        """Rangs croissants des publications de x."""
        return self.lecteur.plages([('listes', self._bornes('n', [x]))])[0][0][0].astype('i8')

    def cites_de(self, places):
        return self._choisir('publications', places, 1)

    def numeros_de(self, places):
        return self._choisir('numeros', places, 0)

    def _choisir(self, table, places, champ):
        """Une colonne de ces publications, dans leur ordre."""
        import numpy as np
        o, r = np.argsort(places, kind='stable'), np.zeros(len(places), dtype=np.int64)
        r[o] = self.lecteur.choisies([(table, np.asarray(places)[o])])[0][champ]
        return r

    def rangs_de(self, numeros):
        """Le rang de chaque publication, par son numéro W ; −1 : elle n'est pas dans le cosmos. Deux vagues : où est-elle, puis ce bloc-là."""
        import numpy as np
        if self._premiers is None:
            self._premiers = self.lecteur.entiere('premiers_numeros')['numero']
        w, l = np.asarray(numeros, dtype=np.uint64), self.lecteur.tables['numeros'].par_bloc
        b, ou, rangs = np.searchsorted(self._premiers, w, side='right') - 1, {}, np.full(len(w), -1, dtype=np.int64)
        blocs = self.lecteur.lire([('par_numero', np.unique(b[b >= 0]))])[0]
        for i in np.flatnonzero(b >= 0).tolist():
            x, y = blocs[int(b[i])]
            p = int(np.searchsorted(x, w[i]))
            if p < len(x) and x[p] == w[i]:
                ou[i] = int(y[p])
        blocs = self.lecteur.lire([('numeros', sorted(set(ou.values())))])[0]
        for i, k in ou.items():
            p = np.flatnonzero(blocs[k][0] == w[i])
            if len(p) != 1:
                impossible('édition incohérente : W%d n\'est pas à sa place' % w[i])
            rangs[i] = k * l + int(p[0])
        return rangs

    def fiches(self, rangs):
        """Numéro W, année, citations et titre de ces publications, dans leur ordre."""
        import numpy as np
        rangs = np.asarray(rangs, dtype=np.int64)
        self.lecteur.lire([(t, np.unique(rangs // self.lecteur.tables[t].par_bloc)) for t in ('numeros', 'titres')])      # une seule vague
        ans = self.LR.code_annee(self._choisir('publications', rangs, 0).astype('<u2').view('<i2'))
        return [{'id': 'W%d' % w, 'annee': None if a == self.LR.AN_INCONNU else int(a) + self.LR.AN0, 'cites': c, 'titre': None if t is None else t.decode('utf-8')}
                for w, a, c, t in zip(self.numeros_de(rangs).tolist(), ans.tolist(), self.cites_de(rangs).tolist(), self.lecteur.textes('titres', rangs.tolist()))]

    def citations(self):
        if 'citations' not in self.racine.lots:
            impossible('pas encore dans cette édition : qui cite qui (cite, citee, flux, absents_cit)', pas_dans_cette_edition=True)
        self.lecteur.poser(dict(self.lecteur.regles, **controler_forme(self.racine, ('citations',))[0]))
        return type('CitationsPortables', (CitationsEdition, self.LR.Citations), {'LR': self.LR})(self)

    def notions_de(self, rangs):
        """Les notions de chaque publication, dans l'ordre où sa source les donne."""
        d = self.lecteur.plages([('etiquettes_debuts', [(int(r), int(r) + 2) for r in rangs])])[0]
        suivre('etiquettes_debuts', [int(x[0][1]) - int(x[0][0]) for x in d])
        return [x[0].tolist() for x in self.lecteur.plages([('etiquettes', [(int(x[0][0]), int(x[0][1])) for x in d])])[0]]

    def communes(self, a, b):
        import numpy as np
        a, b = (x[0] for x in self.lecteur.plages([('listes', self._bornes('n', [a, b]))])[0])
        return np.intersect1d(a, b, assume_unique=True).astype('i8')

    def tous(self, x):
        """Tous les voisins de x, croissants : (voisins, publications communes, code de la première année)."""
        import numpy as np
        if x not in self.lignes:
            self.lignes[x] = tuple(c.astype(np.int64) for c in self.lecteur.plages([('liens', self._bornes('liens', [x]))])[0][0])
        return self.lignes[x]

    def voisins_forts(self, xs, Y='tout'):
        """[(voisins de x, publications communes)], les plus forts d'abord."""
        import numpy as np
        neufs = [x for x in dict.fromkeys(xs) if (Y, x) not in self.fortes]
        table, long_, cpt, N = ('forts', 'forts', self.cpt, self.N) if Y == 'tout' else ('forts_%d' % Y, 'forts%d' % Y, self.cptY[Y], self.NY[Y])
        for x, (v, n) in zip(neufs, self.lecteur.plages([(table, self._bornes(long_, neufs))])[0]) if neufs else []:
            v, n = v.astype(np.int64), n.astype(np.int64)
            o = self._ordres[Y, x] if (Y, x) in self._ordres else np.argsort(-force(self.LR, cpt, N, x, v, n), kind='stable')
            self.fortes[Y, x] = v[o], n[o]
        return [self.fortes[Y, x] for x in xs]

    # ---------------- ce que demandent les commandes
    montre = staticmethod(titre_montre)                          # un nom demandé, tel que l'édition l'écrit

    def publications(self):
        return True

    def tranches(self):
        return True

    def vocabulaire(self, con):
        """Pour « trouver » : la table des notions, celle des mots sous le seuil, et le seuil."""
        import pyarrow as pa
        t, r = self.noeuds, self.lecteur.entiere('mots_rares')
        an1 = self.t['an1']
        an1 = pa.array((an1 + self.LR.AN0) * (an1 != self.LR.AN_INCONNU))
        con.register('notions', pa.table({'noeud': pa.array(range(self.NN), pa.int64()), 'n': pa.array(self.cpt), 'an1': an1, **{c: t[c] for c in ('cle', 'type', 'nom', 'champ')}}))
        con.register('mots_rares', pa.table({'mot': r['mot'], 'n': pa.array(r['n'])}))
        return 'notions', 'mots_rares', self.racine.valeurs['seuil']

    @property
    def noeuds(self):
        import numpy as np
        import pyarrow as pa
        if self._noeuds is None:
            dom, i = self.t['dominant'], self.NN - self.NT
            par_theme = {c: pa.array([x[1][c] for x in self.themes] + [''], pa.large_string()) for c in ('champ', 'sous_champ', 'domaine')}
            qui = pa.array(np.where(dom == 0xFFFF, self.NT, dom))
            self._noeuds = pa.table({'cle': pa.array([x[0] for x in self.themes] + ['K%d' % k for k in range(i)], pa.large_string()),
                                     'type': pa.array(['theme'] * self.NT + ['mot'] * i, pa.large_string()),
                                     'nom': self.lecteur.entiere('notions')['nom'], **{c: a.take(qui) for c, a in par_theme.items()}}).combine_chunks()
        return self._noeuds

    def _parmi(self, x, cibles):
        """(place de chaque cible parmi tous les voisins de x, elle y est)."""
        import numpy as np
        v, cibles = self.tous(x)[0], np.asarray(cibles, dtype=np.int64)
        if not len(v):
            return np.zeros(len(cibles), np.int64), np.zeros(len(cibles), bool)
        p = np.minimum(np.searchsorted(v, cibles), len(v) - 1)
        return p, v[p] == cibles

    def _dates(self, x):
        """(place de chaque voisin de x parmi ceux à 2 publications ou plus, table « dates » de ces voisins)."""
        import numpy as np
        return np.cumsum(self.tous(x)[1] >= 2) - 1, dict(zip([c[0] for c in self.lecteur.tables['dates'].champs], self.lecteur.plages([('dates', self._bornes('deg', [x]))])[0][0]))

    def comptes_exacts(self, X, C, Y=None, fils=1):
        import numpy as np
        p, la = self._parmi(X, C)
        _, n, an1 = self.tous(X)
        ici = lambda t: np.where(la, t[p], 0) if len(t) else np.zeros(len(p), np.int64)
        if Y is None:
            return {'total': ici(n)}
        q, d = self._dates(X)
        q, seul, sue = np.maximum(q, 0), n < 2, an1 != self.LR.AN_INCONNU
        de = lambda c: np.where(seul, 0, d[c].astype(np.int64)[np.minimum(q, len(d[c]) - 1)] if len(d[c]) else 0)
        avant = np.where(seul, sue & (an1 <= Y - self.LR.AN0), de('c%d' % Y)).astype(np.int64)
        sans = np.where(seul, ~sue, de('sans')).astype(np.int64)
        return {'total': ici(n), 'avant': ici(avant), 'apres': ici(n - avant - sans)}

    def compte_graphe(self, x, cibles, Y=None):
        """Comme Graphe.compte_graphe : 0 quand il y a moins de 2 publications communes en tout."""
        import numpy as np
        cibles = np.asarray(cibles, dtype=np.int64)
        v, n = self.voisins_forts([x], Y or 'tout')[0] if len(cibles) <= self.K else (cibles[:0], cibles[:0])
        if len(v):                                               # parmi les plus forts : lignes déjà lues, le plus souvent
            o = np.argsort(v)
            p = np.minimum(np.searchsorted(v[o], cibles), len(o) - 1)
            if (v[o][p] == cibles).all():
                return n[o][p]
        r = self.comptes_exacts(x, cibles, Y)
        return np.where(r['total'] >= 2, r['total' if Y is None else 'avant'], 0)

    def voisinage(self, X, n_min):
        import numpy as np
        v, n, an1 = self.tous(X)
        m = n >= (1 if n_min <= 1 else 2)
        return v[m], n[m].astype(np.float64), an1[m], int(m.sum())

    def _couple(self, a, b):
        """(publications communes, code de la première année) ; lu chez celui des deux qui a le moins de voisins."""
        x, y = (a, b) if self.t['liens'][a] <= self.t['liens'][b] else (b, a)
        p, la = self._parmi(x, [y])
        return (int(self.tous(x)[1][p[0]]), int(self.tous(x)[2][p[0]])) if la[0] else (0, self.LR.AN_INCONNU)

    def maillon(self, a, b):
        n, an1 = self._couple(a, b)
        return (n, an1) if n >= 2 else (0, self.LR.AN_INCONNU)

    def direct(self, X, Y):
        return {'n_direct': self._couple(X, Y)[0]}

    def en_commun(self, a, b):
        import numpy as np
        commun = self.communes(a, b)
        ans, cites = self.lecteur.choisies([('publications', commun)])[0]
        ans, cites = self.LR.code_annee(ans.view('<i2')).astype(np.int64), cites.astype(np.int64)
        if not len(commun):
            return ans, []
        return ans, self.fiches(commun[self.LR._exemples(ans, cites, lambda i: self.lecteur.choisies([('numeros', commun[i])])[0][0].astype(np.int64))])

    # ---------------- preuve
    def signer(self, res):
        """Ajoute à la réponse l'édition qui répond, et de quoi refaire la demande et comparer."""
        res['edition'] = self.edition
        res.pop('preuve', None)
        res['preuve'] = {'edition': self.racine.empreinte, 'demande': self.demande, 'reponse': empreinte(en_json(res, separators=(',', ':'))),
                         'lectures': resume_lectures(self.racine, self.lecteur.lectures())}


class CitationsEdition:
    """Devant liens_reels.Citations : les mêmes comptes sur les tables de l'édition, où une place est un rang."""
    PAR = DEPLIEES

    def __init__(self, G):
        c = lambda t, **k: Colonne(G.lecteur, t, **k)
        self.cp, self.c, self.ip, self.i = (c(t) for t in ('cite_debuts', 'cite', 'citee_debuts', 'citee'))
        self.an = c('publications', champ='annee', faire=lambda x, i: self.LR.code_annee(x.view('<i2')))
        self.tr, self.NT, self.NN = [(c('etiquettes_debuts'), c('etiquettes'))], G.NT, G.NN

    def compter_noeuds(self, places):
        """Une publication citée mille fois n'est lue qu'une fois ; une notion que sa source lui donne deux fois compte une fois, comme dans la carte."""
        import numpy as np
        places, fois = np.unique(np.asarray(places, dtype=np.int64), return_counts=True)
        n = np.zeros(self.NN, dtype=np.int64)
        for i, v in self.LR._deplier(*self.tr[0], places, self.PAR):
            cle = np.unique(i << 32 | v.astype(np.int64))
            n += np.bincount(cle & 0xFFFFFFFF, fois[cle >> 32], self.NN).astype(np.int64)
        return n

    def flux_avec(self, G, X, noeuds, annee_max=None):
        """Par les listes de ces notions, au lieu des étiquettes de toutes les publications citées ou qui citent."""
        import numpy as np
        P, noeuds = G.places(X), np.asarray(noeuds, dtype=np.int64)
        comptes = [np.unique(l, return_counts=True) for l in (self.citees_par(P, annee_max), self.citantes_de(P, annee_max))]
        out = np.zeros((2, len(noeuds)), dtype=np.int64)
        for a, b in _intervalles(G.cpt[noeuds], VAGUE):
            for j, (l,) in enumerate(G.lecteur.plages([('listes', G._bornes('n', noeuds[a:b]))])[0]):
                for s, (u, fois) in enumerate(comptes):
                    if len(u):
                        p = np.minimum(np.searchsorted(u, l), len(u) - 1)
                        out[s, a + j] = fois[p[u[p] == l]].sum()
        return out

    def entre(self, de, vers):
        """Les mêmes couples se lisent des deux côtés : on prend celui qui a le moins de publications."""
        import numpy as np
        if len(de) <= len(vers):
            return super().entre(de, vers)
        l = [v[np.isin(v, de)] for _, v in ((i, v.astype(np.int64)) for i, v in self.LR._deplier(self.ip, self.i, vers, self.PAR))]
        return self.an[np.concatenate(l or [np.zeros(0, np.int64)])]


def resume_lectures(racine, lues):
    return {'nombre': len(lues), 'octets': sum(x[2] for x in lues), 'liste': empreinte(liste_lectures(racine, lues))}


def liste_lectures(racine, lues):
    """« fichier début longueur empreinte », une lecture par ligne."""
    return ''.join('%s %d %d %s\n' % (racine.fichiers[f][0], a, n, e) for f, a, n, e in lues).encode('ascii')


def ouvrir(LR, dossier=None, racine=None):
    """L'édition à lire (dossier, sinon COSMOS_PORTABLE, sinon la première installée) ; None s'il n'y en a pas. racine : une édition d'avant."""
    dossier = dossier or os.environ.get('COSMOS_PORTABLE') or next(iter(editions()), None)
    return type('GraphePortable', (Edition, LR.Graphe), {'LR': LR})(dossier, racine) if dossier else None


# ================================================================ chercher : moteur.Moteur et liens.Index sur une édition
def edition_du_moteur(moteur):
    """L'édition que le moteur lit au lieu des données complètes : COSMOS_PORTABLE l'impose ; sinon la première qui sait chercher par le sens, quand les
    données complètes (moteur : leur dossier) n'y sont pas. None : les données complètes."""
    if os.environ.get('COSMOS_PORTABLE'):
        return os.path.abspath(os.environ['COSMOS_PORTABLE'])
    if os.environ.get('COSMOS_MOTEUR') or os.path.exists(os.path.join(moteur, 'oa', 'index.json')):
        return None
    return next((d for d in editions() if 'sens' in lire_racine(d).lots), None)


def suivre(table, longueurs):
    """longueurs : le début suivant moins le début, pour chaque publication lue. « lire » contrôle un bloc à la fois ; ces deux-là peuvent être dans deux blocs."""
    if min(longueurs, default=0) < 0:
        impossible('édition refusée : « %s », champ « debut » : un début après le suivant' % table)
    tenir(sum(longueurs))


def tenir(lignes):
    """Avant de fabriquer la liste d'autant de numéros de ligne."""
    if lignes * 8 > LUS_MAX:
        impossible('cette lecture remplirait la mémoire (plus de %.1f Go) : aucune réponse' % (LUS_MAX / 1e9))


def rangs_des_voisins(ecarts, K, premier=None):
    """Les lignes de « proches » en rangs, K par publication ; premier : le rang de la première (None : une petite couche, où rien ne s'ajoute)."""
    import numpy as np
    x = ecarts.reshape(-1, K).astype(np.int64)
    if premier is not None:
        x[:, 0] = x[:, 0] + premier + np.arange(len(x)) & 0xFFFFFFFF
    return np.cumsum(x, axis=1)


class Colonne:
    """Une colonne d'une table, prise comme un tableau numpy : un entier, une tranche, des indices dans n'importe quel ordre. Seuls les blocs utiles sont
    lus. par : lignes de la table pour une ligne d'ici (un code de sens en fait autant qu'il a d'axes). faire(valeurs, lignes) : le calcul qui reste."""

    def __init__(self, lecteur, table, champ=None, type_=None, par=0, faire=None):
        import numpy as np
        t = lecteur.tables[table]
        self.lecteur, self.table, self.tables, self.par, self.faire, self.v = lecteur, table, (table,), par, faire, t.par_bloc // max(par, 1)
        self.champ = [c[0] for c in t.champs].index(champ) if champ else 0
        if self.v * max(par, 1) != t.par_bloc or t.nombre % max(par, 1):
            impossible('édition refusée : « %s » ne se partage pas en lignes de %d' % (table, par))
        self.dtype, self.shape = np.dtype(type_ or '<u%d' % TYPES[t.champs[self.champ][1]]), (t.nombre // max(par, 1),) + ((par,) if par else ())
        self.ndim = len(self.shape)

    def __len__(self):
        return self.shape[0]

    def __array__(self, dtype=None, copy=None):
        x = self[:]
        return x if dtype is None else x.astype(dtype)

    def __getitem__(self, i):
        import numpy as np
        if isinstance(i, tuple):                                 # c[g, j]
            return self[int(i[0])][i[1:]]
        if isinstance(i, slice):
            i = range(*i.indices(len(self)))
            tenir(len(i))
            return self._lire(np.arange(i.start, i.stop, i.step, dtype=np.int64))
        i = np.asarray(i)
        i = np.flatnonzero(i) if i.dtype == bool else i.astype(np.int64)
        i = np.where(i < 0, i + len(self), i)
        if i.size and not (i.min() >= 0 and i.max() < len(self)):
            raise IndexError('%s : ligne hors de la table' % self.table)
        x = self._lire(i.ravel())
        return x[0] if i.ndim == 0 else x.reshape(i.shape + x.shape[1:])

    def _lire(self, i):
        import numpy as np
        u, ou = np.unique(i // self.v, return_inverse=True)
        if len(u) > BLOCS_VAGUE:                                 # par vagues, dans l'ordre des blocs : la mémoire ne suit pas la taille de la demande
            o = np.argsort(ou, kind='stable')
            coupes = np.searchsorted(ou[o], np.arange(BLOCS_VAGUE, len(u), BLOCS_VAGUE))
            y = np.concatenate([Colonne._lire(self, i[x]) for x in np.split(o, coupes)])
            x = np.empty_like(y)
            x[o] = y
            return x
        blocs = self.lecteur.lire([(self.table, u)])[0]
        rien = np.zeros(0, '<u%d' % TYPES[self.lecteur.tables[self.table].champs[self.champ][1]])
        x = np.concatenate([blocs[k][self.champ] for k in u.tolist()] or [rien]).reshape((-1,) + self.shape[1:])[ou * self.v + i % self.v]      # seul le dernier bloc est court
        return x.view(self.dtype) if self.faire is None else self.faire(x, i)

    def suivre(self, longueurs):
        suivre(self.table, longueurs.tolist())

    def croissante(self, x, liste):
        self.lecteur.croissante(self.table, x, liste)


class Gardee(Colonne):
    """La même, d'une petite couche balayée en entier à chaque demande : gardée en mémoire dès la première prise. Ses blocs comptent dans chaque preuve."""
    tout = None

    def _lire(self, i):
        import numpy as np
        t = self.lecteur.tables[self.table]
        if self.tout is None:
            self.lecteur.source.prendre(self.lecteur.racine.fichiers_de(self.table))
            tenir(len(self))
            self.tout = super()._lire(np.arange(len(self), dtype=np.int64))
        elif not t.base:
            self.lecteur.trace.update((self.table, b) for b in range(t.blocs))
        return self.tout[i]


class Calculee(Colonne):
    """Une colonne qui se déduit d'autres : faire(lignes) -> valeurs. tables : celles qu'elle lit."""

    def __init__(self, n, faire, tables=()):
        self.shape, self.ndim, self._lire, self.tables, self.table = (n,), 1, faire, tables, ' et '.join(tables) or 'numéros de ligne'


class PasEncore:
    """Ce que cette édition n'a pas encore : le dire, jamais répondre autre chose."""

    def __init__(self, quoi, **k):
        self.quoi = quoi
        self.__dict__.update(k)

    def _dire(self, *a, **k):
        raise ValueError('pas encore dans cette édition : ' + self.quoi)
    __getitem__ = voisins = lignes = chercher = _dire


class Proches:
    """Les seize voisins rangés d'avance : pour les publications, les mêmes appels que liens.Graphe ; pour une petite couche, ceux de son tableau."""
    en_ram = False

    def __init__(self, sens, table, K, version):
        r = sens.racine
        self.c, self.K, self.version, self.soi, self.octets = Colonne(sens.lecteur, table, par=K), K, version, table == 'proches', sum(r.fichiers[k][1] for k in r.fichiers_de(table))

    def voisins(self, P):
        """(m,) -> (m, K) rangs croissants."""
        import numpy as np
        P = np.asarray(P, dtype=np.int64)
        x = self.c[P].astype(np.int64)
        x[:, 0] = x[:, 0] + P * self.soi & 0xFFFFFFFF
        return np.cumsum(x, axis=1)                              # tous dans l'édition : « Lecteur._controler » l'a vu

    def __getitem__(self, ligne):
        return self.voisins([ligne])[0]


class CoucheEdition:
    """Mêmes champs que moteur.Couche."""

    def __init__(self, sens, nom, n, mm, titres=None):
        self.sens, self.nom, self.n, self.mm, self.titres = sens, nom, n, mm, titres
        self.dossier, self.complet, self.perimes, self.debuts = sens.dossier, True, [], [0]
        self.gpu, self.res_n, self.hote = {}, {}, {}
        self.index = {'n': n, 'fichiers': [], 'faits': [], 'date': sens.dates.get(nom)}

    def source_refaite(self):
        return False

    def disque(self):
        r = self.sens.racine
        return sum(r.fichiers[k][1] for x in {t for c in self.mm.values() for t in c.tables} for k in r.fichiers_de(x))

    def tout_lire(self, colonnes):
        if self.nom == 'oa':
            self.sens.tout_lire([self.mm[x] for x in colonnes])

    def echantillon(self):
        """Les mêmes publications que langage.Briques.echantillon tire dans les données complètes."""
        return self.sens.lecteur.entiere('echantillon') if self.nom == 'oa' else None


class FichesEdition:
    """Comme liens.Fiches. Ni le fichier ni la ligne d'origine : l'édition ne les a pas."""

    def __init__(self, sens):
        self.lecteur = sens.lecteur

    def lire(self, lignes):
        import numpy as np
        L = np.unique(np.asarray(lignes, dtype=np.int64))
        (annee, cites), r = self.lecteur.choisies([('publications', L), ('reperes', L)])
        noms = [c[0] for c in self.lecteur.tables['reperes'].champs]
        n, t = r[noms.index('exemplaires')], r[noms.index('type')]
        return {l: {'titre': (x or b'').decode('utf-8', 'replace'), 'cites': int(c), 'annee': int(a), 'n': int(e), 'type': int(y), 'source': None, 'ligne_source': None}
                for l, x, c, a, e, y in zip(L.tolist(), self.lecteur.textes('titres', L.tolist()), cites, annee.astype(np.int16), n, t)}


def archive_de_poids(x, absents):
    """Les octets d'un .npz qui dit ce que dit le dictionnaire x (nombres, listes, tenseurs, dictionnaires de tenseurs). Les mêmes octets sur toute machine.
    absents : {« clé/nom » : forme} des tenseurs que l'édition garde ailleurs, en blocs."""
    import io
    import zipfile

    import numpy as np
    tableaux, reste = {}, {'absents': absents}
    for cle, v in x.items():
        for nom, w in {'%s/%s' % (cle, a): b for a, b in v.items()}.items() if isinstance(v, dict) else [(cle, v)]:
            if hasattr(w, 'numpy'):
                tableaux[nom] = w.contiguous().numpy()
            else:
                reste[nom] = w
    tableaux['reste'], f = np.frombuffer(en_json(reste), np.uint8), io.BytesIO()
    with zipfile.ZipFile(f, 'w') as z:
        for nom, v in tableaux.items():
            i, o = zipfile.ZipInfo(nom + '.npy'), io.BytesIO()
            i.create_system = 3
            np.lib.format.write_array(o, v, allow_pickle=False)
            z.writestr(i, o.getvalue())
    return f.getvalue()


def controler_piece(nom, source):
    """Un petit fichier du moteur (son chemin, ou ses octets) vient de l'édition, donc d'un inconnu : la place que prendra ce qu'il contient est comptée avant de l'ouvrir."""
    import io
    import zipfile

    import numpy as np
    with open(source, 'rb') if isinstance(source, str) else io.BytesIO(source) as f:
        if nom.endswith('.json'):
            o = f.read(JSON_MAX + 1)
            try:
                bon = len(o) <= JSON_MAX and (json.loads(o), True)[1]
            except (ValueError, RecursionError):
                bon = False
            return bon or impossible('édition refusée : %s est illisible, ou trop gros' % nom)

        def entier(z, i):
            """Un tableau dit combien il a de nombres avant de les donner, et numpy prend la place d'après ce qu'il dit."""
            with z.open(i) as t:
                lire = {(1, 0): np.lib.format.read_array_header_1_0, (2, 0): np.lib.format.read_array_header_2_0}[np.lib.format.read_magic(t)]
                forme, _, type_ = lire(t)
                return not type_.hasobject and all(x >= 0 for x in forme) and math.prod(forme) * type_.itemsize == i.file_size - t.tell() and (type_.itemsize > 0 or not math.prod(forme))
        try:                                                     # une archive zip : ce qu'elle dépliera est écrit dedans
            with zipfile.ZipFile(f) as z:
                bon = sum(i.file_size for i in z.infolist()) <= PIECE_MAX and z.testzip() is None and all(entier(z, i) for i in z.infolist())
        except (zipfile.BadZipFile, zlib.error, EOFError, KeyError, NotImplementedError, RuntimeError, ValueError):
            bon = False
        return bon or impossible('édition refusée : %s est illisible, ou trop gros une fois décomprimé' % nom)


def lire_poids(chemin):
    """Le dictionnaire que « archive_de_poids » a rangé. Un .pt peut porter un programme, que torch.load exécute dans ses versions d'avant 2.6 ; un .npz, non : une édition
    ne contient aucun .pt. À la place des tenseurs absents, des nombres qui se verraient."""
    import numpy as np
    import torch
    with np.load(chemin) as z:
        plat = json.loads(z['reste'].tobytes())
        absents = plat.pop('absents')
        if not all(len(l) == 2 and all(type(x) is int for x in l) and 0 < l[0] <= 1 << 31 and 0 < l[1] <= 1 << 16 for l in absents.values()):
            impossible('édition refusée : %s annonce un tableau démesuré' % os.path.basename(chemin))
        plat.update({nom: torch.full((1, d), float('nan')).expand(n, d) for nom, (n, d) in absents.items()})
        plat.update({nom: torch.from_numpy(z[nom]) for nom in z.files if nom != 'reste'})
    x = {}
    for nom, v in plat.items():
        cle, _, a = nom.partition('/')
        if a:
            x.setdefault(cle, {})[a] = v
        else:
            x[cle] = v
    return x


class Sens:
    """La recherche par le sens d'une édition : ce que le moteur lit, sous la forme où il le lit. Une ligne de la couche oa est un rang de l'édition, et les
    publications d'un groupe se suivent : l'ordre rangé de l'index est celui de l'édition."""

    def __init__(self, dossier, racine=None):
        import numpy as np
        self.dossier, self.lecteur, self.declares, self.donnes = dossier, Lecteur(dossier, racine), {}, None
        r = self.racine = self.lecteur.racine
        if 'sens' not in r.lots:
            impossible('cette édition ne sait pas encore chercher par le sens (%s)' % r.dire(), pas_dans_cette_edition=True)
        lots = ('socle', 'sens', 'mots', 'seize_voisins')
        self.lecteur.poser(controler_forme(r, lots)[0])
        self.n, self.D, V = r.valeurs['publications'], r.valeurs['axes'], r.valeurs
        self._poser()
        with open(os.path.join(dossier, 'moteur', 'themes.json'), 'rb') as f:
            self.lecteur.poser(controler_forme(r, lots, len(noms_des_themes(f.read())))[0])
        self.g = self.lecteur.entiere('groupes')
        self.debut = np.concatenate([[0], np.cumsum(self.g['n'].astype(np.int64))])
        self.centres = self.lecteur.entiere('groupes_centres')['axe'].view('<i2').reshape(-1, self.D)      # en 1/4096
        self.prevision = self.lecteur.entiere('axes')['prevision'].astype(np.int64)
        controler_groupes(r, self.g)
        self.sources = self.lecteur.entiere('sources') if 'sources' in r.tables else None
        if self.sources:
            controler_sources(r, self.sources)
            self.cles_des_sources = self.sources['cle'].to_pylist()

    def _poser(self):
        """Écrit dans <édition>/moteur les petits fichiers que le moteur lit tels quels (réduction, carte, élève…), s'ils n'y sont pas déjà."""
        x, a, contenu = {k: v.to_pylist() if hasattr(v, 'to_pylist') else v.tolist() for k, v in self.lecteur.entiere('pieces').items()}, 0, None
        for nom, date, attendue, n in zip(x['nom'], x['date'], x['empreinte'], x['octets']):
            if not PIECE.fullmatch(nom):
                impossible('édition refusée : fichier « %s » inattendu' % nom[:60])
            f = os.path.join(self.dossier, 'moteur', *nom.split('/'))
            bon = lambda: os.path.exists(f) and os.path.getsize(f) == n and empreinte_fichier(f) == attendue
            if bon():                                            # posé par un lancement d'avant, ou venu avec le dossier
                controler_piece(nom, f)
            else:
                contenu = self.lecteur.entiere('pieces_octets')['octet'] if contenu is None else contenu
                o = contenu[a:a + n].tobytes()
                if len(o) != n or hashlib.sha256(o).hexdigest() != attendue:
                    impossible('édition refusée : %s n\'a pas l\'empreinte annoncée' % nom)
                controler_piece(nom, o)
                try:
                    ecrire(f, o)
                except OSError:                                  # un autre programme vient de le poser, et le lit
                    if not bon():
                        raise
            try:
                t = time.mktime(time.strptime(date, '%Y-%m-%d %H:%M:%S'))      # l'adaptateur compare la date écrite, à l'heure de la machine
            except (ValueError, OverflowError):
                impossible('édition refusée : « pieces », champ « date » : ce n\'est pas une date')
            if os.path.getmtime(f) != t:
                os.utime(f, (t, t))
            a += n
        self.dates = lire_json(self.dossier, 'moteur', 'couches.json')

    def recommencer(self, moteur):
        """Une nouvelle demande : trace vide, limite entière, et rien de gardé qui ferait lire moins : la même demande lit toujours les mêmes blocs."""
        self.compteurs_a_zero()
        moteur._zones.clear()
        moteur._zones_tailles.clear()
        moteur.__dict__.pop('_centres', None)

    def vecteurs(self, sorte, textes, lire):
        """Les nombres d'un texte viennent du modèle de langue : la preuve les déclare, elle ne les refait pas. sorte : « adaptee » ou « grand » (la question
        ramenée aux axes des codes), « place » (distance, direction, constellation et trois thèmes : où le texte tombe sur la carte). lire() : le modèle. Pour rejouer une preuve, « donnes » les porte et le modèle ne sert pas."""
        import torch
        if any((sorte, x) not in self.declares for x in textes):
            if self.donnes is not None:
                raise ValueError('la preuve ne porte pas les nombres (« %s ») d\'un texte de sa demande' % sorte)
            trace = set(self.lecteur.trace)
            X = lire()
            self.lecteur.trace.clear()                           # les mots de l'élève : lus pour ce passage, pas pour la réponse
            self.lecteur.trace.update(trace)
            for x, v in zip(textes, X):
                self.declares.setdefault((sorte, x), v)
        return torch.stack([self.declares[sorte, x] for x in textes])

    def signer(self, demande, res):
        """Ajoute à la réponse d'une commande du moteur l'édition et la preuve (Edition.signer) ; avec « preuve » dans la demande, les nombres des textes aussi :
        elle se rejoue alors sans modèle de langue. Rien pour « etat », qui décrit la machine, ni pour « --relire », où le modèle trie les titres."""
        res['edition'] = self.dire()
        if demande['commande'] == 'etat' or demande.get('relire'):
            return
        lues, textes = self.lecteur.lectures(), [[sorte, x, base64.b64encode(v.cpu().numpy().astype('<f4').tobytes()).decode('ascii')] for (sorte, x), v in self.declares.items()]
        res['preuve'] = {'edition': self.racine.empreinte, 'demande': {k: v for k, v in demande.items() if k != 'preuve' and v is not None},
                         'reponse': empreinte(en_json({k: v for k, v in res.items() if k not in ('durees', 'preuve')}, separators=(',', ':'))),
                         'vecteurs': textes if demande.get('preuve') else {'nombre': len(textes), 'empreinte': empreinte(en_json(textes, separators=(',', ':')))},
                         'lectures': resume_lectures(self.racine, lues)}

    def donner(self, vecteurs):
        """Les nombres que porte une preuve ; ValueError s'ils n'ont pas la forme attendue."""
        import numpy as np
        import torch
        r = {}
        for sorte, x, v in vecteurs:
            v = np.frombuffer(base64.b64decode(v, validate=True), '<f4')
            if not (isinstance(x, str) and np.isfinite(v).all() and {'place': v.size == 8, 'grand': v.size == self.D, 'adaptee': v.size == 2 * self.D}.get(sorte)):
                raise ValueError('nombres mal formés')
            r[sorte, x] = torch.from_numpy((v.reshape(2, -1) if sorte == 'adaptee' else v).copy())
        self.donnes = r

    def compteurs_a_zero(self):
        self.declares = dict(self.donnes or {})
        self.lecteur.trace.clear()
        self.lecteur.source.lu = self.lecteur.source.plages = 0

    def zone_rangee(self, d_max):
        """Toutes les publications à d_max du centre au plus se lisent-elles sans balayer la carte ?"""
        return math.floor(d_max * 65535) <= self.racine.valeurs['zone']

    def dans_la_zone(self, d_max):
        """-> garde(rangs) : est-ce à d_max du centre au plus ? D'après la zone rangée, qui se lit d'un coup ; None si elle ne va pas jusque-là."""
        import numpy as np
        if d_max is None or not self.zone_rangee(d_max):
            return None
        L = self.lecteur
        L.source.prendre(self.racine.fichiers_de('zone'))
        n = bisect.bisect_right(Colonne(L, 'zone', 'd'), math.floor(d_max * 65535))
        r = np.sort(np.append(Colonne(L, 'zone', 'rang')[:n].astype(np.int64), self.n))
        return lambda l: r[np.searchsorted(r, l)] == l

    def _code(self, lignes):
        """-> faire(écarts, rangs) d'une Colonne ; lignes(i) : le rang de la ligne i."""
        import numpy as np

        def faire(x, i):
            g, ou = np.unique(np.searchsorted(self.debut, lignes(i), side='right') - 1, return_inverse=True)
            return (x + prevu(self.centres, self.prevision, g)[ou]).view(np.int8)
        return faire

    def couches(self):
        import moteur as M
        import numpy as np
        from outils import cellules
        L, out = self.lecteur, {}

        def cellule(c, table):
            autres = L.entiere(table)                            # quelques-unes ne se recalculent pas

            def faire(i):
                x, p = cellules(c['dir'][i] / 32767, c['d'][i] / 65535), np.searchsorted(autres['rang'], i)
                la = np.flatnonzero(np.append(autres['rang'], 0xFFFFFFFF)[p] == i)
                x[la] = autres['cellule'][p[la]]
                return x
            return Calculee(len(c['d']), faire, c['dir'].tables + c['d'].tables)
        r = lambda x, t=None: Colonne(L, 'reperes', x, t)
        c = {'dir': Colonne(L, 'directions', None, '<i2', 3), 'd': r('d'), 'cat': r('cat'), 'theme': r('theme'), 'richesse': r('richesse'), 'id': Colonne(L, 'numeros'),
             'an': Colonne(L, 'publications', 'annee', 'u1', faire=lambda x, i: M.octet_annee(x.astype(np.int16))),
             'cites': Colonne(L, 'publications', 'cites', 'u1', faire=lambda x, i: M.octet_cites(x.astype(np.int64))),
             'ex': Colonne(L, 'reperes', 'exemplaires', '<u2', faire=lambda x, i: np.minimum(x, 65535).astype(np.uint16)),
             'code': Colonne(L, 'codes', None, 'i1', self.D, self._code(lambda i: i))}
        out['oa'] = CoucheEdition(self, 'oa', self.n, dict(c, cellule=cellule(c, 'cellules_autres')))
        for nom in ('sujets', 'moissons'):
            if nom in L.tables:
                c = {x: Gardee(L, nom, x) for x in ('d', 'cat', 'an', 'theme', 'cites', 'ex')}
                c.update(dir=Gardee(L, nom + '_directions', None, '<i2', 3), code=Gardee(L, nom + '_codes', None, 'i1', self.D))
                n = len(c['d'])
                numero = (Gardee(L, 'moissons_origine', 'numero', faire=lambda x, i: x.astype(np.uint64)) if nom == 'moissons' else      # il a des trous : toutes les fiches ne sont pas entrées
                          Calculee(n, lambda i: i.astype(np.uint64)))
                out[nom] = CoucheEdition(self, nom, n, dict(c, cellule=cellule(c, nom + '_cellules'), id=numero))
        if 'sujets' in out:
            x = L.entiere('sujets_textes')
            out['sujets'].titres = {'noms': x['titre'].to_pylist(), 'refs': x['ref'].to_pylist()}
        return out

    def index(self, moteur):
        import liens
        return type('IndexDEdition', (IndexEdition, liens.Index), {})(moteur, self)

    def comptes_des_mots(self):
        """liens.Mots, sans relire toute la table des comptes à l'ouverture."""
        import liens
        m = liens.Mots.__new__(liens.Mots)
        m.comptes, m.total, m.vide, m._bits = Colonne(self.lecteur, 'mots_comptes'), self.racine.valeurs['mots'], self.racine.valeurs['mot_vide'], {}
        self.cases('mots_comptes', len(m.comptes))
        return m

    def cases(self, table, n):
        """La case d'un mot se calcule sans l'édition (liens.case_mot) : les tables rangées par case les ont toutes."""
        import liens
        if n != liens.CASES_MOTS:
            impossible('édition refusée : « %s » a %s cases, il en faut %s' % (table, milliers(n), milliers(liens.CASES_MOTS)))

    def index_mots(self, mots):
        import liens
        if 'mots' not in self.racine.lots:
            return PasEncore('la recherche par les mots des titres (« --sans-mots » pour s\'en passer)')
        self.cases('mots_debuts', self.lecteur.tables['mots_debuts'].nombre - 1)
        return type('MotsDEdition', (MotsEdition, liens.IndexMots), {})(self, mots)

    def dire(self):
        return 'édition portable « %s » : %s publications ; %s ; empreinte %s%s' % (self.racine.nom, milliers(self.n), self.racine.dire(), self.racine.empreinte, self.laissees())

    def laissees(self):
        """Ce que l'édition n'a pas et que la carte entière a : à dire, pour qu'une fiche qui manque ne passe jamais pour absente du cosmos."""
        n = self.racine.valeurs.get('fiches_dehors')
        return ' ; %s fiches récoltées sont restées dehors (« portable.py sources »)' % milliers(n) if n else ''

    def ans(self):
        import numpy as np
        return self.lecteur.entiere('annees')['n'].astype(np.int64)

    def trouver(self, numero):
        """Le rang d'une publication ; −1 : elle n'est pas dans le cosmos."""
        return int(Edition.rangs_de(self, [numero])[0])
    _premiers = None                                             # voir Edition.rangs_de

    def textes_moissons(self, lignes):
        """Titres, adresses, types et sources de ces fiches."""
        import numpy as np
        s = Colonne(self.lecteur, 'moissons_origine', 'source')[np.asarray(lignes, np.int64)]
        if not (self.sources['admise'][s] & (s > 0)).all():
            impossible('édition refusée : « moissons_origine », champ « source » : une fiche d\'une source qui n\'est pas admise')
        return [[None if x is None else x.decode('utf-8') for x in self.lecteur.textes('moissons_textes', lignes, c)] for c in range(3)] + [[self.cles_des_sources[i] for i in s.tolist()]]

    def eleve(self, Eleve):
        """L'élève, dont la grande table des mots reste dans l'édition : une question n'en lit que ses propres mots."""
        import numpy as np
        import torch
        e = Eleve('cpu')
        mots = Colonne(self.lecteur, 'eleve_mots', None, '<f4', e.mod.mots.embedding_dim)
        vrai = e.mod.mots

        class Mots(torch.nn.Module):
            def forward(self, ids, per_sample_weights=None):
                u, ou = np.unique(ids.numpy(), return_inverse=True)
                rien = np.flatnonzero(u == vrai.padding_idx)
                return torch.nn.functional.embedding_bag(torch.from_numpy(ou.reshape(ids.shape)), torch.from_numpy(mots[u]), mode='sum', per_sample_weights=per_sample_weights,
                                                         padding_idx=int(rien[0]) if len(rien) else None)
        e.mod.mots = Mots()
        return e

    def tout_lire(self, colonnes):
        """Un balayage de toutes les publications : seulement si tout ce qu'il lit est sur le disque."""
        r, s = self.racine, self.lecteur.source
        loin = {k for c in colonnes for t in c.tables for k in r.fichiers_de(t) if s.de_loin(k)}
        if loin:
            impossible('cette demande parcourt toutes les publications : il faut l\'édition complète sur le disque (il manque %.1f Go ; '
                       '« python cosmos/portable.py installer ADRESSE --empreinte EMPREINTE --tout »)' % (sum(r.fichiers[k][1] for k in loin) / 1e9), pas_a_distance=True)


class IndexEdition:
    """Mêmes champs que liens.Index, mêmes réponses. (« Sens.index » la marie à liens.Index, qui garde le reste.)"""

    def __init__(self, moteur, sens):
        import liens
        import moteur as M
        import numpy as np
        L, g = sens.lecteur, sens.g
        self.sens, self.torch, self.dev, self.cuda, self.red, self.etat = sens, moteur.torch, moteur.dev, moteur.cuda, moteur.red, liens.lire_etat()
        self.C, self.K, self.seuil_q, self._etalon = self.etat['C'], self.etat['K'], self.etat['seuil_qualite'], None
        if (self.C, self.etat['n']) != (len(g['n']), sens.n):
            impossible('édition refusée : liens/etat.json ne compte pas les groupes ou les publications de cette édition')
        self.debut, self.tailles, self.nq = sens.debut, g['n'].astype(np.int64), g['nq'].astype(np.int64)
        self.cat, self.cat_q = (np.stack([g['%s%d' % (x, i)] for i in range(8)], axis=1).astype(np.int64) for x in ('cat', 'cat_q'))
        self.centres = Colonne(L, 'groupes_vecteurs', None, '<f4', sens.D)
        self.appuis(sens.centres.astype(np.float32) / np.float32(4096))
        oa = moteur.couches['oa'].mm
        self.tri, self.numeros = {x: oa[x] for x in liens.TRI + ['richesse']}, oa['id'].__getitem__
        self.richesse_lignes = oa['richesse']
        self.ordre = self.rang = Calculee(sens.n, lambda i: i)
        self.rangee = M.Zone('oa', self.ordre, oa['code'])
        self.rangee.mm.update({c: v for c, v in self.tri.items() if c != 'code'})
        self.rangee.tout_lire = moteur.couches['oa'].tout_lire
        S = sens.racine.valeurs['groupes_proches']
        self.gv, self.gs, self.gl = (Colonne(L, 'groupes_voisins', x, t, S) for x, t in (('voisin', '<i4'), ('ressemblance', '<f2'), ('liens', None)))
        absent, version = 'les seize voisins de chaque publication (sans --graphe : recherche par l\'index)', sens.racine.valeurs['graphe']
        self.graphe = PasEncore(absent, version=version, K=self.K, en_ram=False, octets=0)
        self.couches = {x: (self.graphe, self.graphe) for x in ('sujets', 'moissons')}
        if 'seize_voisins' in sens.racine.lots:                  # une petite couche sans voisins rangés : par l'index, comme sur la carte
            self.couches = {x: (Proches(sens, x + '_proches', self.K, version), self.graphe) for x in self.couches if x + '_proches' in L.tables}
            self.graphe = Proches(sens, 'proches', self.K, version)
        self.stats = {'an': np.stack([g['an%d' % i] for i in (1, 2, 3)], axis=1), 'd': g['d'], 'theme': g['theme'], 'theme_part': g['part'],
                      'reps': Colonne(L, 'groupes_representants', None, None, 5)}
        self.fiches, self.titres = FichesEdition(sens), TitresEdition(sens) if 'mots' in sens.racine.lots else PasEncore('les titres exacts')

    def rassembler(self, ids, qualite):
        """Tous les blocs de ces groupes en une vague, puis comme liens.Index."""
        import numpy as np
        from liens import plages
        ids = np.sort(np.asarray(ids, dtype=np.int64))
        tenir(int(self.tailles[ids].sum()))
        P = plages(self.debut[ids], self.nq[ids] if qualite else self.tailles[ids])
        self.sens.lecteur.prevoir([(c.table, np.unique(P // c.v)) for c in (self.tri['code'], self.tri['d'])])
        return super().rassembler(ids, qualite)

    def groupes_vers(self, centre, smin):
        ids = super().groupes_vers(centre, smin)
        tenir(int(self.tailles[ids].sum()))                      # l'appelant fait la liste de leurs lignes
        return ids

    def zone(self, seuil):
        """(positions, codes) des publications à d ≤ seuil / 65535. Une table les donne jusqu'à une certaine distance ; au-delà, il faut tout parcourir."""
        import numpy as np
        L, r = self.sens.lecteur, self.sens.racine
        if seuil > r.valeurs['zone']:
            self.sens.tout_lire([self.tri['d'], self.tri['code']])
            return super().zone(seuil)
        L.source.prendre(r.fichiers_de('zone') + r.fichiers_de('zone_codes'))
        n = self.taille_de_zone(seuil)
        P = Colonne(L, 'zone', 'rang')[:n].astype(np.int64)
        return P, Colonne(L, 'zone_codes', None, 'i1', self.sens.D, self.sens._code(lambda i: P[i]))[:n]

    def taille_de_zone(self, seuil):
        if seuil > self.sens.racine.valeurs['zone']:
            self.sens.tout_lire([self.tri['d']])
            return super().taille_de_zone(seuil)
        return bisect.bisect_right(Colonne(self.sens.lecteur, 'zone', 'd'), seuil)      # croissants


class NombresLus:
    """Combien de mots porte chaque titre nommé par les listes de la demande : rangé avec elles, donc jamais lu à part."""

    def __init__(self):
        self.listes = []

    def __getitem__(self, lignes):
        import numpy as np
        if len(self.listes) > 1:
            r, n = (np.concatenate(x) for x in zip(*self.listes))
            r, i = np.unique(r, return_index=True)
            self.listes = [(r, n[i])]
        r, n = self.listes[0]
        p = np.minimum(np.searchsorted(r, lignes), len(r) - 1)
        assert np.array_equal(r[p], lignes)
        return n[p]


class MotsEdition:
    """Mêmes réponses que liens.IndexMots (« Sens.index_mots » les marie). La liste d'un mot : les rangs des titres qui le portent."""

    def __init__(self, sens, mots):
        L = sens.lecteur
        self.lecteur, self.mots, self.fiches, self.numero, self.nombre = L, mots, FichesEdition(sens), Colonne(L, 'numeros'), NombresLus()
        self.debuts, self.listes = Colonne(L, 'mots_debuts'), [Colonne(L, 'mots_listes', x) for x in ('rang', 'nombre')]
        self.taille = Calculee(len(self.debuts) - 1, lambda c: self.debuts[c + 1] - self.debuts[c])

    def lignes(self, case):
        import numpy as np
        a, b = self.debuts[[case, case + 1]].tolist()
        suivre('mots_debuts', [b - a])
        r, n = (x[a:b] for x in self.listes)
        self.lecteur.croissante('mots_listes', r)
        self.nombre.listes.append((r.astype(np.int64), n))
        return r.astype(np.int64)

    def prevenir(self, lignes):
        import numpy as np
        t, l = self.lecteur.tables, np.array(lignes, dtype=np.int64)
        self.lecteur.prevoir([(x, np.unique(l // t[x].par_bloc)) for x in ('numeros', 'titres')])

    def chercher(self, texte, k, garde=None, tard=None):
        import numpy as np
        self.nombre.listes = []
        cases = np.array([c for _, l, _ in self.termes(texte).values() for c in l], dtype=np.int64)
        if len(cases):                                           # toutes les listes en une vague
            v, bornes = self.listes[0].v, self.debuts[np.stack([cases, cases + 1], axis=1)].astype(np.int64).tolist()
            suivre('mots_debuts', [b - a for a, b in bornes])
            self.lecteur.prevoir([('mots_listes', np.unique(np.concatenate([np.arange(a // v, -(-b // v)) for a, b in bornes])))])
        return super().chercher(texte, k, garde, tard)


class TitresEdition:
    """Mêmes réponses que liens.Titres."""

    def __init__(self, sens):
        L = sens.lecteur
        self.debuts, self.empreinte, self.rang = Colonne(L, 'titres_debuts'), Colonne(L, 'titres_exacts', 'empreinte'), Colonne(L, 'titres_exacts', 'rang')
        self.B = (len(self.debuts) - 1).bit_length() - 1

    def lignes(self, cle, premieres=None):
        import numpy as np
        cle = int(cle)
        if not cle:
            return np.zeros(0, np.int64)
        k = cle >> (48 - self.B)
        a, b = self.debuts[[k >> 16, (k >> 16) + 1]].tolist()
        suivre('titres_debuts', [b - a])
        empreintes = self.empreinte[a:b]
        self.empreinte.lecteur.croissante('titres_exacts', empreintes)
        x, y = np.searchsorted(empreintes, np.uint16(k & 0xFFFF), 'left'), np.searchsorted(empreintes, np.uint16(k & 0xFFFF), 'right')
        return self.rang[a + int(x):a + int(y)].astype(np.int64)


# ================================================================ construire (demande les données complètes)
class Ecrire:
    """Les blocs d'une table, dans des fichiers de FICHIER_MAX octets environ. La table n'existe que quand son plan (<nom>.plan.npz) est écrit."""

    secondes, fils = 0.0, None                                   # passées à comprimer et à écrire, toutes tables ensemble ; les fils qui compriment

    def __init__(self, dossier, nom, champs, base=False, par=1):
        """par : lignes de la table pour une chose rangée (un code : une par axe) ; un bloc n'en coupe aucune."""
        self.dossier, self.nom, self.champs, self.base = dossier, nom, [tuple(c.split(':')) for c in champs.split()], base
        self.par_bloc, self.reste, self.nombre = LIGNES.get(nom, 4096) * par, None, 0
        self.f, self.numero, self.ici, self.ou, self.tailles, self.empreintes = None, -1, 0, [], [], []

    def ajouter(self, *colonnes):
        import numpy as np
        if self.reste is None:
            self.reste = [[] if c[1] == 'texte' else np.zeros(0, '<u%d' % TYPES[c[1]]) for c in self.champs]
        for i, (c, x) in enumerate(zip(self.champs, colonnes)):
            self.reste[i] = self.reste[i] + list(x) if c[1] == 'texte' else np.concatenate([self.reste[i], np.asarray(x).astype(self.reste[i].dtype)])
        assert len({len(x) for x in self.reste}) == 1
        from concurrent.futures import ThreadPoolExecutor
        n, t = len(self.reste[0]) // self.par_bloc * self.par_bloc, time.time()
        Ecrire.fils = Ecrire.fils or ThreadPoolExecutor(max(1, FILS))
        for o, e in Ecrire.fils.map(lambda a: self._bloc([x[a:a + self.par_bloc] for x in self.reste]), range(0, n, self.par_bloc)):      # rendus dans l'ordre
            self._poser(o, e, self.par_bloc)
        self.reste = [x[n:] for x in self.reste]
        Ecrire.secondes += time.time() - t

    def _bloc(self, colonnes):
        o = coder(self.champs, colonnes)
        return o, court(o)

    def _poser(self, o, e, lignes):
        if self.f is None or (len(self.tailles) % PAR_PAGE == 0 and self.ici >= FICHIER_MAX):
            if self.f:
                self.f.close()
            self.numero, self.ici = self.numero + 1, 0
            self.f = open(os.path.join(self.dossier, '%s_%02d.bin' % (self.nom, self.numero)), 'wb')
        if len(self.tailles) % PAR_PAGE == 0:
            _de_la_place(self.dossier)
            self.ou.append((self.numero, self.ici))
        self.f.write(o)
        self.ici += len(o)
        self.nombre += lignes
        self.tailles.append(len(o))
        self.empreintes.append(e)

    def etat(self):
        """Où en est la table, pour la reprendre là. (Pas pour une table de textes.)"""
        import numpy as np
        if self.f:
            self.f.flush()
            os.fsync(self.f.fileno())
        return {'ici': [self.numero, self.ici, self.nombre], 'ou': np.array(self.ou, dtype=np.int64).reshape(-1, 2), 'tailles': np.array(self.tailles, dtype='<u4'),
                'empreintes': np.frombuffer(b''.join(self.empreintes), np.uint8), **{'reste%d' % i: x for i, x in enumerate(self.reste or [])}}

    def reprendre(self, e):
        """Repart de cet état : ce qui a été écrit après lui est effacé."""
        self.numero, self.ici, self.nombre = e['ici'].tolist()
        self.ou, self.tailles, o = [tuple(x) for x in e['ou'].tolist()], e['tailles'].tolist(), e['empreintes'].tobytes()
        self.empreintes = [o[i:i + 16] for i in range(0, len(o), 16)]
        self.reste = [e['reste%d' % i] for i in range(len(self.champs))] if 'reste0' in e else None
        if self.numero >= 0:
            self.f = open(os.path.join(self.dossier, '%s_%02d.bin' % (self.nom, self.numero)), 'r+b')
            if os.fstat(self.f.fileno()).st_size < self.ici:
                sys.exit('%s : plus court que ce qui a été écrit ; refaire cette table' % self.f.name)
            self.f.truncate(self.ici)
            self.f.seek(self.ici)

    def clore(self):
        import numpy as np
        if self.reste is not None and len(self.reste[0]):
            self._poser(*self._bloc(self.reste), len(self.reste[0]))
        if self.f:
            self.f.close()
        np.savez(os.path.join(self.dossier, 'plan.tmp.npz'), base=self.base, nombre=self.nombre, par_bloc=self.par_bloc, champs=' '.join(':'.join(c) for c in self.champs),
                 fichiers=self.numero + 1, ou=np.array(self.ou, dtype=np.int64).reshape(-1, 2), tailles=np.array(self.tailles, dtype='<u4'),
                 empreintes=np.frombuffer(b''.join(self.empreintes), np.uint8).reshape(-1, 16))
        os.replace(os.path.join(self.dossier, 'plan.tmp.npz'), os.path.join(self.dossier, self.nom + '.plan.npz'))
        return self.nombre


def faite(dossier, *tables):
    return all(os.path.exists(os.path.join(dossier, t + '.plan.npz')) for t in tables)


def sceller(dossier, lot, valeurs, tables, avant):
    """Écrit la table des blocs du lot et la racine, au bout de celle d'avant (pour le premier lot : l'en-tête et le nom). Rend l'empreinte de l'édition."""
    import numpy as np
    r = Racine(avant) if b'\nlot ' in avant else None
    numero, page = (len(r.fichiers), len(r.pages)) if r else (0, 0)
    fichiers, lignes, pages, octets = [], [], [], bytearray()
    for nom in tables:
        with np.load(os.path.join(dossier, nom + '.plan.npz')) as z:
            p = {k: z[k] for k in z.files}
        lignes.append('table %s %d %d %d %d %d %d %s' % (nom, p['base'], p['nombre'], p['par_bloc'], len(p['tailles']), page + len(pages), len(octets), p['champs']))
        premier = numero + 2 + len(fichiers)
        fichiers += ['%s_%02d.bin' % (nom, i) for i in range(int(p['fichiers']))]
        for i, (f, a) in enumerate(p['ou'].tolist()):
            s = slice(i * PAR_PAGE, (i + 1) * PAR_PAGE)
            o = (premier + f).to_bytes(4, 'little') + a.to_bytes(8, 'little') + p['tailles'][s].tobytes() + p['empreintes'][s].tobytes()
            pages.append(empreinte(o))
            octets += o
    ecrire(os.path.join(dossier, 'table_%s.bin' % lot), bytes(octets))
    fichiers.insert(0, 'table_%s.bin' % lot)
    lignes = (['lot ' + lot] + ['valeur %s %d' % x for x in valeurs.items()]
              + ['fichier %d %s %d %s' % (numero + 1 + i, f, os.path.getsize(os.path.join(dossier, f)), empreinte_fichier(os.path.join(dossier, f))) for i, f in enumerate(fichiers)]
              + lignes + ['page ' + e for e in pages])
    octets = avant + ('\n'.join(lignes) + '\n').encode('utf-8')
    r = Racine(octets)
    ecrire(os.path.join(dossier, 'racine.txt'), octets)
    return r.empreinte


def _de_la_place(d):
    """S'arrête avant de remplir le disque : d'autres programmes y écrivent."""
    if shutil.disk_usage(d).free < DISQUE_MIN:
        sys.exit('moins de %.0f Go libres sur le disque de l\'édition : je m\'arrête. Les tables finies sont gardées ; la même commande reprend où j\'en étais.' % (DISQUE_MIN / 1e9))


def _hebergeable(d):
    """S'arrête si une édition ne pourrait pas être déposée telle quelle : un fichier trop gros, ou trop de fichiers."""
    x = {f: os.path.getsize(os.path.join(d, f)) for f in os.listdir(d) if f.endswith('.bin') or f == 'racine.txt'}
    gros = sorted(f for f in x if x[f] > HEBERGE[0])
    if gros or len(x) > HEBERGE[1]:
        sys.exit('%s : l\'édition ne pourrait pas être déposée chez un hébergeur (%d octets par fichier et %d fichiers au plus). Je m\'arrête, rien n\'est effacé.' % (
            'fichier trop gros : ' + ', '.join(gros) if gros else '%d fichiers' % len(x), *HEBERGE))


def _patienter(LR):
    """Entre deux morceaux : attend la fin d'une pause demandée, sans tenir de mémoire ; s'arrête s'il en reste trop peu de libre."""
    if LR.en_pause(LR.DRAPEAU_JEU):
        note('pause demandée : j\'attends')
        LR.borner_memoire(500)
        while LR.en_pause(LR.DRAPEAU_JEU):
            time.sleep(REGARD)
        LR.borner_memoire(MEMOIRE_MO)
        note('je reprends')
    if ram_libre() < LIBRE_MIN:
        sys.exit('moins de %.0f Go de mémoire libre : je m\'arrête. La même commande reprend où j\'en étais.' % (LIBRE_MIN / 1e9))


def _memes_sources(LR, ML, d):
    """Une édition vient d'une seule carte : des données changées depuis le premier lancement arrêtent la construction."""
    ici = {}
    dossiers = (LR.SORTIE, LR.GRAPHE, LR.CIT) + ((os.path.join(ML[0].MOTEUR, 'oa'), os.path.join(ML[0].MOTEUR, 'liens')) if ML else ())
    for x in [LR.GARDES] + [os.path.join(x, f) for x in dossiers if os.path.isdir(x) for f in sorted(os.listdir(x)) if f.endswith(('.npy', '.npz', '.bin', '.parquet'))]:
        s = os.stat(x)
        ici['/'.join(x.replace('\\', '/').split('/')[-2:])] = [s.st_size, s.st_mtime_ns]
    f = os.path.join(d, 'sources.tmp.json')
    if not os.path.exists(f):
        ecrire(f, json.dumps(ici).encode())
    avant = lire_json(f)
    change = sorted(k for k in {*avant, *ici} if avant.get(k) != ici.get(k))
    if change:
        sys.exit('les données ont changé depuis le début de cette construction (%s) : il faut la refaire dans un dossier neuf' % ', '.join(change[:5]))


def _intervalles(longueurs, paquet):
    """Notions de suite, coupées tous les « paquet » entiers environ : (première, dernière + 1)."""
    import numpy as np
    cumul, a, n = np.concatenate([[0], np.cumsum(longueurs)]), 0, len(longueurs)
    while a < n:
        b = min(n, max(a + 1, int(np.searchsorted(cumul, cumul[a] + paquet, side='right')) - 1))
        yield a, b
        a = b


def _fichiers(LR, G, colonnes):
    """Chaque fichier d'origine : (première place, dernière + 1, table lue, ligne de chacune de ces places)."""
    import numpy as np
    import pyarrow as pa
    import pyarrow.compute as pc
    import pyarrow.parquet as pq
    info, NP = lire_json(LR.SORTIE, 'fichiers.json'), int(G.N)
    bases, gidx, gardes = list(info['bases']), np.load(os.path.join(LR.SORTIE, 'places_gidx.npy'), mmap_mode='r'), np.load(LR.GARDES, mmap_mode='r')
    for k, f in enumerate(info['fichiers']):
        _patienter(LR)
        a, b = int(bases[k]), int(bases[k + 1]) if k + 1 < len(bases) else NP
        if a == b:
            continue
        g = np.asarray(gidx[a:b]).astype(np.int64)
        tri = np.argsort(g, kind='stable')
        w = np.zeros(b - a, dtype=np.int64)
        w[tri] = np.asarray(gardes[g[tri]])
        t = pq.read_table(LR._chemin_source(f), columns=['id'] + colonnes)
        x = pc.cast(pc.utf8_slice_codeunits(t['id'], 1), pa.int64()).to_numpy()
        o = np.argsort(x, kind='stable')
        p = o[np.searchsorted(x[o], w, side='right') - 1]        # deux fois dans le fichier : la dernière, comme la carte
        if not (x[p] == w).all():
            sys.exit('publications introuvables dans %s : rien n\'est gardé' % f)
        yield a, b, t, p
        if k % 200 == 199:
            note('%s : %d fichiers sur %d' % (' et '.join(colonnes), k + 1, len(info['fichiers'])))


def _annees(LR, G, d):
    """L'année exacte de chaque publication (la carte ne garde que 1900 à 2026) ; 0 : inconnue. Contrôlée contre la carte."""
    import numpy as np
    out, carte = np.zeros(int(G.N), dtype=np.int16), np.load(os.path.join(LR.SORTIE, 'places_annee.npy'), mmap_mode='r')
    for a, b, t, p in _fichiers(LR, G, ['annee']):
        y = t['annee'].fill_null(0).to_numpy()[p].astype(np.int64)
        if not np.array_equal(LR.code_annee(y), carte[a:b]) or not (np.abs(y) < 1 << 15).all():
            sys.exit('années différentes de celles de la carte : rien n\'est gardé')
        out[a:b] = y
    return out


def _moteur(LR):
    """(moteur, liens) quand leurs données décrivent les mêmes publications que les liens réels ; sinon None."""
    import liens
    import moteur
    meme = os.path.normcase(os.path.abspath(moteur.F_IDS)) == os.path.normcase(os.path.abspath(LR.GARDES))
    return (moteur, liens) if meme and os.path.exists(os.path.join(moteur.MOTEUR, 'oa', 'index.json')) else None


def _cases(LR, NP, ML):
    """La case de chaque publication (par place) : son groupe de sens ; sans les groupes, son thème principal ; sinon la même pour toutes."""
    import numpy as np
    f = os.path.join(LR.CIT, 'places_theme_principal.npy')
    if not ML:
        return np.array(np.load(f, mmap_mode='r')) if os.path.exists(f) else np.zeros(NP, dtype=np.uint16)
    ordre, debut, case = ML[1].ouvrir('ordre'), ML[1].ouvrir('groupe_debut')[:], np.zeros(NP, dtype=np.uint32)
    assert len(ordre) == debut[-1] == NP
    for a in range(0, NP, PAQUET):
        o = np.asarray(ordre[a:a + PAQUET])
        case[o] = np.searchsorted(debut, np.arange(a, a + len(o)), side='right') - 1
    return case


def _rangees(LR, case, annee):
    """Les publications dans l'ordre de l'édition : case, citations décroissantes, année, numéro W. Par paquets : places, rang dans gardes_ids, année,
    citations."""
    import numpy as np
    S, NP = LR.SORTIE, len(case)
    effectif = np.zeros(int(case.max(initial=0)) + 2, dtype=np.int64)
    for a in range(0, NP, PAQUET):
        effectif += np.bincount(case[a:a + PAQUET], minlength=len(effectif))
    gidx, cites = (np.load(os.path.join(S, 'places_%s.npy' % x), mmap_mode='r') for x in ('gidx', 'cites'))
    for t0, t1 in _intervalles(effectif, RANGES):
        _patienter(LR)
        p = np.concatenate([a + np.flatnonzero((case[a:a + PAQUET] >= t0) & (case[a:a + PAQUET] < t1)) for a in range(0, NP, PAQUET)] or [np.zeros(0, np.int64)])
        g, c, y = (np.asarray(x[p]).astype(np.int64) for x in (gidx, cites, annee))
        o = np.lexsort((g, y, -c, case[p]))                      # le rang dans gardes_ids suit le numéro W
        yield p[o], g[o], y[o], c[o]


def _publications(LR, G, d, ML):
    """Écrit l'année, les citations et le numéro W de chaque publication, et le rang de chacune pour la suite."""
    import numpy as np
    NP, annee = int(G.N), _annees(LR, G, d)
    np.save(os.path.join(d, 'annee.tmp.npy'), annee)
    gardes, rang, r0 = np.load(LR.GARDES, mmap_mode='r'), np.zeros(NP, dtype=np.uint32), 0
    p1, p2, bloc = Ecrire(d, 'publications', 'annee:u16 cites:u32', True), Ecrire(d, 'numeros', 'numero:u64'), np.full(len(gardes), 0xFFFFFFFF, dtype=np.uint32)
    for p, g, y, c in _rangees(LR, _cases(LR, NP, ML), annee):
        rang[p] = np.arange(r0, r0 + len(p), dtype=np.uint32)
        bloc[g] = np.arange(r0, r0 + len(p)) // p2.par_bloc
        w, tri = np.zeros(len(g), dtype=np.int64), np.argsort(g, kind='stable')
        w[tri] = np.asarray(gardes[g[tri]])                      # lus dans l'ordre du disque
        p1.ajouter(y, c)
        p2.ajouter(w)
        r0 += len(p)
    assert r0 == NP
    np.save(os.path.join(d, 'rang.tmp.npy'), rang)
    p1.clore()
    p2.clore()
    p3, p4 = Ecrire(d, 'par_numero', 'numero:u64:ecarts bloc:u32'), Ecrire(d, 'premiers_numeros', 'numero:u64:ecarts', True)
    premiers = []
    for a in range(0, len(gardes), PAQUET):
        la = np.flatnonzero(bloc[a:a + PAQUET] != 0xFFFFFFFF)
        w, vus = np.asarray(gardes[a:a + PAQUET])[la], p3.nombre + (len(p3.reste[0]) if p3.reste else 0)
        premiers.append(w[-vus % p3.par_bloc::p3.par_bloc])
        p3.ajouter(w, bloc[a:a + PAQUET][la])
    assert p3.clore() == NP
    p4.ajouter(np.concatenate(premiers))
    p4.clore()


def _listes(LR, G, d, rang):
    import numpy as np
    ptr, t = np.asarray(G.post_ptr).astype(np.int64), Ecrire(d, 'listes', 'rang:u32:ecarts')
    long_ = np.diff(ptr)
    if not (long_ == np.asarray(G.cpt)).all():
        sys.exit('nombres de publications différents de ceux de la carte : rien n\'est gardé')
    for a, b in _intervalles(long_, PAQUET):
        _patienter(LR)
        cle = np.repeat(np.arange(b - a), long_[a:b]) << 32 | rang[np.asarray(G.post[ptr[a]:ptr[b]])].astype(np.int64)
        cle.sort()
        t.ajouter(cle & 0xFFFFFFFF)
    t.clore()


def _voisins_comptes(LR, G, tr, an, ptr, a, b):
    """Tous les voisins des notions a à b − 1, comptés dans les publications : notion, voisin (croissants), publications communes, première année,
    publications sans année. Les étiquettes sont lues dans l'ordre du disque : au hasard, la carte entière prendrait des jours (mesuré le 23/12/2026)."""
    import numpy as np
    NN = G.NN
    px, qui = np.array(G.post[ptr[a]:ptr[b]]), np.repeat(np.arange(b - a, dtype=np.uint32), np.diff(ptr[a:b + 1]))
    o = np.argsort(px, kind='stable')
    px, qui, faits = px[o].astype(np.int64), qui[o], []
    del o
    y = np.asarray(an[px]).astype(np.uint8)
    for tp, td in tr:                                        # chaque tranche a ses notions à elle : un couple n'est que dans une
        c = np.concatenate([(qui[i].astype(np.int64) * NN + v) << 8 | y[i] for i, v in LR._serie(tp, td, px)] or [np.zeros(0, np.int64)])
        c.sort()
        k = c >> 8
        deb = np.flatnonzero(np.concatenate([[True], k[1:] != k[:-1]])) if len(k) else np.zeros(0, np.int64)
        sans = np.add.reduceat((c & 255) == LR.AN_INCONNU, deb, dtype=np.int64) if len(deb) else deb
        k, an1, n = k[deb], (c[deb] & 255).astype(np.uint8), np.diff(np.append(deb, len(k)))
        m = k // NN != k % NN - a
        faits.append((k[m], n[m].astype(np.uint32), an1[m], sans[m].astype(np.uint32)))
    k, n, an1, sans = (np.concatenate(z) for z in zip(*faits))
    del faits, px, qui, y
    o = np.argsort(k, kind='stable')
    k = k[o]
    return k // NN + a, (k % NN).astype(np.uint32), n[o], an1[o], sans[o]


def _liens(LR, G, d):
    """TOUS les voisins de chaque notion ; ceux qui ont 2 publications communes ou plus sont comparés un à un au graphe."""
    import numpy as np
    ptr, gp, NN = np.asarray(G.post_ptr).astype(np.int64), np.asarray(G.ptr).astype(np.int64), G.NN
    long_, an, tr = np.diff(ptr), np.load(os.path.join(LR.SORTIE, 'places_annee.npy'), mmap_mode='r'), LR._tranches_lues()
    t, s, combien = Ecrire(d, 'liens', 'voisin:u32:ecarts n:u32 an1:u8'), Ecrire(d, 'dates', ' '.join('c%d:u32' % Y for Y in LR.COUPURES) + ' sans:u32'), np.zeros(NN, dtype=np.int64)
    reprise, faites = os.path.join(d, 'liens_reprise.tmp.npz'), 0
    if os.path.exists(reprise):
        with np.load(reprise) as z:
            e = {k: z[k] for k in z.files}
        faites, combien = int(e['faites']), e['combien']
        for x, y in (('t_', t), ('s_', s)):
            y.reprendre({k[2:]: v for k, v in e.items() if k.startswith(x)})
        note('voisins : je reprends à la notion %d sur %d' % (faites, NN))
    for a, b in ((faites + x, faites + y) for x, y in _intervalles(long_[faites:], GROSSE)):
        _patienter(LR)
        x, v, n, an1, sans = _voisins_comptes(LR, G, tr, an, ptr, a, b)
        m, z = n >= 2, slice(int(gp[a]), int(gp[b]))
        if not all(np.array_equal(p, np.asarray(q[z])) for p, q in ((v[m], G.voisin), (n[m], G.n), (an1[m], G.an1))):
            sys.exit('liens recomptés différents du graphe (notions %d à %d) : rien n\'est gardé' % (a, b))
        combien[a:b] = np.bincount(x - a, minlength=b - a)
        t.ajouter(v, n, an1)
        s.ajouter(*(np.asarray(G.c[Y][z]) for Y in LR.COUPURES), sans[m])
        np.savez(reprise + '.npz', faites=b, combien=combien, **{'t_' + k: v for k, v in t.etat().items()}, **{'s_' + k: v for k, v in s.etat().items()})
        os.replace(reprise + '.npz', reprise)                    # une tranche faite n'est jamais refaite
        note('voisins : notion %d sur %d' % (b, NN))
    np.save(os.path.join(d, 'combien.tmp.npy'), combien)
    t.clore()
    s.clore()


def _forts(LR, G, d):
    """Les voisins les plus forts, en tout et à chaque date, et les lignes dont l'ordre ne se recalcule pas."""
    import numpy as np
    ordres, combien, gp, NN = Ecrire(d, 'ordres', 'date:u16 notion:u32 place:u8', True), {}, np.asarray(G.ptr).astype(np.int64), G.NN
    for Y in ('tout',) + tuple(LR.COUPURES):
        sq, cpt, N = G.sq[Y], np.asarray(G.cpt if Y == 'tout' else G.cptY[Y]), G.N if Y == 'tout' else G.NY[Y]
        t = Ecrire(d, 'forts' if Y == 'tout' else 'forts_%d' % Y, 'voisin:u32:ecarts n:u32')
        l = combien[Y] = np.zeros(NN, dtype=np.int64)
        for a, b in _intervalles(np.diff(gp) + 1, PAQUET):
            _patienter(LR)
            v = np.asarray(sq[a:b]).astype(np.int64)
            bon, x = v != int(LR.VIDE), np.broadcast_to(np.arange(a, b)[:, None], v.shape)
            cle = np.repeat(np.arange(b - a), np.diff(gp[a:b + 1])) * NN + np.asarray(G.voisin[gp[a]:gp[b]])
            p = np.searchsorted(cle, (x[bon] - a) * NN + v[bon])
            assert (cle[p] == (x[bon] - a) * NN + v[bon]).all()
            n = np.zeros(v.shape, dtype=np.int64)
            n[bon] = np.asarray((G.n if Y == 'tout' else G.c[Y])[gp[a]:gp[b]])[p]
            o = np.argsort(np.where(bon, v, NN), axis=1, kind='stable')      # les cases vides vont au bout
            v2, n2, bon2 = (np.take_along_axis(z, o, 1) for z in (v, n, bon))
            f = np.full(v.shape, np.inf)
            f[bon2] = -force(LR, cpt, N, x[bon2], v2[bon2], n2[bon2])
            r = np.argsort(f, axis=1, kind='stable')
            for i in np.flatnonzero((np.take_along_axis(v2, r, 1) != v).any(1)).tolist():
                z = np.searchsorted(v2[i][bon2[i]], v[i][bon[i]])
                ordres.ajouter(np.full(len(z), 0 if Y == 'tout' else Y), np.full(len(z), a + i), z)
            l[a:b] = bon.sum(1)
            t.ajouter(v2[bon2], n2[bon2])
        t.clore()
    note('voisins les plus forts : %d places gardées telles quelles' % ordres.clore())
    np.savez(os.path.join(d, 'forts.tmp.npz'), **{str(k): v for k, v in combien.items()})


def _notions(LR, G, d):
    import numpy as np
    import pyarrow.compute as pc
    import pyarrow.parquet as pq
    S = LR.SORTIE
    t = pq.read_table(os.path.join(S, 'noeuds.parquet'), columns=['cle', 'nom', 'an1', 'champ', 'sous_champ', 'domaine'])
    an1, dom = t['an1'].to_numpy().astype(np.int64), np.asarray(G.dom).astype(np.int64)
    if t['cle'].to_pylist() != [x[0] for x in G.themes] + ['K%d' % i for i in range(G.NN - G.NT)]:
        sys.exit('clés des notions inattendues : rien n\'est gardé')
    e, vus, touches = Ecrire(d, 'notions', 'nom:texte', True), 0, {}
    for x in t['nom'].to_batches() if hasattr(t['nom'], 'to_batches') else t['nom'].chunks:
        e.ajouter(_retirer([None if y is None else y.encode('utf-8') for y in x.to_pylist()], vus, touches))
        vus += len(x)
    e.clore()
    ecrire(os.path.join(d, 'notions_retires.tmp.json'), en_json([[r, touches[r]] for r in sorted(touches)]))
    forts, combien = np.load(os.path.join(d, 'forts.tmp.npz')), np.load(os.path.join(d, 'combien.tmp.npy'))
    colonnes = {'n': G.cpt, 'an1': np.where(an1 == 0, LR.AN_INCONNU, an1 - LR.AN0), 'deg': G.deg, 'liens': combien, 'forts': forts['tout'], 'dominant': np.where(dom < 0, 0xFFFF, dom)}
    for Y in LR.COUPURES:
        colonnes.update({'n%d' % Y: G.cptY[Y], 'deg%d' % Y: G.degY[Y], 'forts%d' % Y: forts[str(Y)]})
    types = {'an1': 'u8', 'dominant': 'u16'}
    e = Ecrire(d, 'notions_nombres', ' '.join('%s:%s' % (k, types.get(k, 'u32')) for k in colonnes), True)
    e.ajouter(*(np.asarray(x) for x in colonnes.values()))
    par = e.par_bloc
    e.clore()
    e = Ecrire(d, 'notions_sommes', ' '.join(k + ':u64' for k in _sommees(colonnes)), True)
    e.ajouter(*(_sommes(colonnes[k], par) for k in _sommees(colonnes)))
    e.clore()
    e = Ecrire(d, 'themes', 'cle:texte nom:texte sous_champ:texte champ:texte domaine:texte', True)
    e.ajouter(*([(x[0] if k == 'cle' else x[1][k]).encode('utf-8') for x in G.themes] for k in ('cle', 'nom', 'sous_champ', 'champ', 'domaine')))
    e.clore()
    seuil = lire_json(S, 'vocabulaire.json')['seuil']
    mots = pq.read_table(os.path.join(S, 'mots.parquet'), columns=['mot', 'n'])
    mots = mots.filter(pc.less(mots['n'], seuil)).sort_by('mot')
    e = Ecrire(d, 'mots_rares', 'mot:texte n:u32', True)
    e.ajouter(_retirer([x.encode('utf-8') for x in mots['mot'].to_pylist()], 0, {}), mots['n'].to_numpy())
    e.clore()


def _par_publication(LR, G, d, rang, nom, type_, colonnes, faire):
    """Une valeur par publication, prise dans le fichier d'origine qui la porte : faire(table lue, lignes voulues) -> tableau arrow. Rend ces valeurs
    dans l'ordre de l'édition, par paquets ; d'abord en vrac par tranches de rangs, puis rangées."""
    import numpy as np
    import pyarrow as pa
    NP = int(G.N)
    forme, seaux = pa.schema([('rang', pa.uint32()), ('valeur', type_)]), -(-NP // SEAU)
    noms = [os.path.join(d, '%s_%03d.tmp.arrow' % (nom, i)) for i in range(seaux)]
    vracs, vus = [pa.ipc.new_file(f, forme, options=pa.ipc.IpcWriteOptions(compression='zstd')) for f in noms], 0
    try:
        for a, b, t, p in _fichiers(LR, G, colonnes):
            _de_la_place(d)
            r = rang[a:b]
            o = np.argsort(r, kind='stable')
            r, valeurs = r[o], faire(t, p[o])
            bornes = np.searchsorted(r, np.arange(seaux + 1, dtype=np.int64) * SEAU)
            for i in np.flatnonzero(np.diff(bornes)).tolist():
                z = slice(int(bornes[i]), int(bornes[i + 1]))
                vracs[i].write_batch(pa.record_batch([pa.array(r[z]), valeurs.slice(z.start, z.stop - z.start)], schema=forme))
        while vracs:
            vracs.pop().close()
        for f in noms:
            _patienter(LR)
            with pa.OSFile(f) as m:
                t = pa.ipc.open_file(m).read_all()
            o = np.argsort(t['rang'].to_numpy(), kind='stable')
            if not (t['rang'].to_numpy()[o] == np.arange(vus, vus + len(o))).all():
                sys.exit('%s : publications en trop ou en moins, rien n\'est gardé' % nom)
            for a in range(0, len(o), 25_000):
                yield t['valeur'].take(pa.array(o[a:a + 25_000])).combine_chunks()
            vus += len(o)
            del t
        if vus != NP:
            sys.exit('%s : publications en moins, rien n\'est gardé' % nom)
    finally:                                                     # même arrêté en route : ces fichiers pèsent autant que la table, et ne servent plus
        while vracs:                                             # fermés et oubliés : sinon Windows refuse de les effacer
            vracs.pop().close()
        for f in noms:
            os.remove(f)


def _entier(x):
    """Un seul tableau arrow, que l'on ait reçu un tableau ou des morceaux."""
    import pyarrow as pa
    return x.combine_chunks() if isinstance(x, pa.ChunkedArray) else x


def _retirer(textes, ici, touches):
    """Des titres (octets UTF-8 ou None) dont le premier est à la ligne « ici » : tels qu'une édition les montre. touches reçoit {ligne: titre changé}."""
    for i, t in enumerate(textes):
        if t and (AROBASE_OCTETS.search(t) or CHIFFRES_OCTETS.search(t)):
            x = t.decode('utf-8')
            if (y := titre_montre(x)) != x:
                textes[i], touches[ici + i] = y.encode('utf-8'), y
    return textes


def _combien(d, marque, *tables):
    """Le nombre de titres de ces tables où la construction a mis cette marque."""
    return sum(marque in t for x in tables for _, t in lire_json(d, x + '_retires.tmp.json'))


def _titres(LR, G, d, rang):
    import pyarrow as pa
    e, vus, touches = Ecrire(d, 'titres', 'titre:texte'), 0, {}
    for x in _par_publication(LR, G, d, rang, 'titres', pa.large_binary(), ['titre'], lambda t, p: _entier(t['titre'].take(pa.array(p)).cast(pa.large_binary()))):
        try:
            _entier(x).cast(pa.large_string())                   # contrôle l'UTF-8 ; un lecteur refuse un bloc où un texte n'en est pas
            l = _entier(x).to_pylist()
        except pa.ArrowInvalid:
            l = [None if t is None else t.decode('utf-8', 'replace').encode('utf-8') for t in _entier(x).to_pylist()]
        e.ajouter(_retirer(l, vus, touches))
        vus += len(l)
    ecrire(os.path.join(d, 'titres_retires.tmp.json'), en_json([[r, touches[r]] for r in sorted(touches)]))      # avant le plan : la table des titres exacts en a besoin
    e.clore()


def _etiquettes(LR, G, d, rang):
    """Les notions de chaque publication comme « kw W123 » les donne : la colonne des thèmes, puis celle des mots-clés (minuscules, espaces réduits, une fois
    chacun), dans l'ordre du fichier ; sans les mots sous le seuil, qui ne sont pas des notions."""
    import numpy as np
    import pyarrow as pa
    import pyarrow.compute as pc
    import pyarrow.parquet as pq
    themes = pa.array([x[0] for x in G.themes], pa.large_string())
    vocabulaire = pq.read_table(os.path.join(LR.SORTIE, 'vocabulaire.parquet'), columns=['mot'])['mot'].cast(pa.large_string()).combine_chunks()

    def faire(t, p):
        morceaux = []
        for colonne, connues, base, propre in (('sujets', themes, 0, lambda m: m), ('mots', vocabulaire, G.NT, lambda m: re.sub(r'\s+', ' ', m).strip().lower())):
            x = _entier(t[colonne].take(pa.array(p)))
            de = pc.dictionary_encode(pc.list_flatten(x))
            n = pc.index_in(pa.array([None if m is None else propre(m) for m in de.dictionary.to_pylist()], pa.large_string()), value_set=connues, skip_nulls=True)
            n = n.fill_null(-1).to_numpy(zero_copy_only=False).astype(np.int64)
            i = de.indices.fill_null(len(n)).to_numpy(zero_copy_only=False)
            n, qui = np.append(n, -1)[i], pc.list_parent_indices(x).to_numpy().astype(np.int64)
            cle = qui[n >= 0] << 32 | n[n >= 0] + base
            if colonne == 'mots':
                cle = cle[np.sort(np.unique(cle, return_index=True)[1])]
            morceaux.append(cle)
        cle = np.concatenate(morceaux)
        cle = cle[np.argsort(cle >> 32, kind='stable')]
        debuts = np.concatenate([[0], np.cumsum(np.bincount(cle >> 32, minlength=len(p)))])
        return pa.LargeListArray.from_arrays(pa.array(debuts), pa.array((cle & 0xFFFFFFFF).astype(np.uint32)))
    e1, e2, vues = Ecrire(d, 'etiquettes', 'notion:u32:liste'), Ecrire(d, 'etiquettes_debuts', 'debut:u64:ecarts'), 0
    for x in _par_publication(LR, G, d, rang, 'etiquettes', pa.large_list(pa.uint32()), ['sujets', 'mots'], faire):
        l = pc.list_value_length(x).to_numpy(zero_copy_only=False)
        e1.ajouter(pc.list_flatten(x).to_numpy(zero_copy_only=False))
        e2.ajouter(vues + np.cumsum(l) - l)
        vues += int(l.sum())
    e2.ajouter([vues])
    e1.clore()
    e2.clore()


def _ranges(LI, rang):
    """Les publications par paquets de groupes entiers : (premier groupe, dernier + 1, premier rang, dernier + 1, place, ligne). Le point rangé p de l'index a
    le rang « premier + place[p - premier] » ; « ligne » : la ligne d'origine de chaque rang."""
    import numpy as np
    debut, ordre = LI.ouvrir('groupe_debut')[:], LI.ouvrir('ordre')
    for g0, g1 in _intervalles(np.diff(debut), max(PAQUET // 8, 1)):
        a, b = int(debut[g0]), int(debut[g1])
        l = np.asarray(ordre[a:b]).astype(np.int64)
        place = np.asarray(rang[l]).astype(np.int64) - a
        ligne = np.full(b - a, -1, dtype=np.int64)
        ligne[place] = l                                         # un rang hors du paquet : IndexError, l'ordre de l'édition n'est pas celui des groupes
        assert (ligne >= 0).all() and (place >= 0).all()
        yield g0, g1, a, b, place, ligne


def _controler_places(LR, M, annee):
    """Le moteur et les liens réels parlent-ils des mêmes publications, ligne pour ligne ? Rend (exemplaires, type) par ligne."""
    import numpy as np
    import pyarrow.parquet as pq
    d = os.path.join(M.MOTEUR, 'oa')
    index, S = lire_json(d, 'index.json'), LR.SORTIE
    gidx, cites, gardes = np.load(os.path.join(S, 'places_gidx.npy'), mmap_mode='r'), np.load(os.path.join(S, 'places_cites.npy'), mmap_mode='r'), np.load(LR.GARDES, mmap_mode='r')
    ids, an, oc, ex = (np.load(os.path.join(d, x + '.npy'), mmap_mode='r') for x in ('id', 'an', 'cites', 'ex'))
    assert len(ids) == len(gidx) == index['n']
    n, type_ = np.zeros(len(ids), dtype=np.uint32), np.zeros(len(ids), dtype=np.uint8)
    for f in index['fichiers']:
        _patienter(LR)
        s = slice(f['debut'], f['debut'] + f['lignes'])
        t = {k: v.to_numpy().astype(np.int64) for k, v in zip(('annee', 'cites', 'n', 'type'), pq.read_table(os.path.join(M.PLACES, f['nom']), columns=['annee', 'cites', 'n', 'type']).columns)}
        g = np.asarray(gidx[s]).astype(np.int64)
        tri, w = np.argsort(g, kind='stable'), np.zeros(len(g), dtype=np.int64)
        w[tri] = np.asarray(gardes[g[tri]])
        if not all(np.array_equal(x, y) for x, y in ((w, np.asarray(ids[s]).astype(np.int64)), (t['annee'], annee[s]), (t['cites'], np.asarray(cites[s])), (M.octet_annee(t['annee']), an[s]),
                                                     (M.octet_cites(t['cites']), oc[s]), (np.minimum(t['n'], 65535), ex[s]))) or not (0 <= t['type'].min() and t['type'].max() < 256):
            sys.exit('%s : le moteur et les liens réels ne décrivent pas les mêmes publications ; rien n\'est gardé' % f['nom'])
        n[s], type_[s] = t['n'], t['type']
    return n, type_


def _reperes(LR, ML, d, rang):
    import numpy as np
    M, LI = ML
    n, type_ = _controler_places(LR, M, np.load(os.path.join(d, 'annee.tmp.npy'), mmap_mode='r'))
    theme, tri = np.array(np.load(os.path.join(M.MOTEUR, 'oa', 'theme.npy'), mmap_mode='r')), {x: LI.ouvrir('tri_' + x) for x in ('d', 'cat', 'richesse', 'cites')}
    nq, q, e = LI.ouvrir('groupe_nq')[:], LI.lire_etat()['seuil_qualite'], Ecrire(d, 'reperes', 'd:u16 cat:u8 richesse:u8 type:u8 theme:u16 exemplaires:u32')
    debut = LI.ouvrir('groupe_debut')[:]
    for g0, g1, a, b, place, ligne in _ranges(LI, rang):
        _patienter(LR)
        x = {}
        for c, v in tri.items():
            x[c] = np.zeros(b - a, dtype=v.dtype)
            x[c][place] = v[a:b]
        qui, bon = np.repeat(np.arange(g0, g1), np.diff(debut[g0:g1 + 1])), x['cites'] >= q
        if not (np.array_equal(np.bincount(qui[bon] - g0, minlength=g1 - g0), nq[g0:g1]) and (np.arange(a, b)[bon] < (debut[:-1] + nq)[qui[bon]]).all()):
            sys.exit('groupes %d à %d : les plus citées ne sont pas en tête ; rien n\'est gardé' % (g0, g1))
        e.ajouter(x['d'], x['cat'], x['richesse'], type_[ligne], theme[ligne], n[ligne])
    e.clore()


def _directions(LR, ML, d, rang):
    """Les directions ; et la cellule des rares publications où elle ne se recalcule pas."""
    import numpy as np
    from outils import cellules
    M, LI = ML
    dirs, dist, cel = (np.load(os.path.join(M.MOTEUR, 'oa', x + '.npy'), mmap_mode='r') for x in ('dir', 'd', 'cellule'))
    autres = []
    for a in range(0, len(dist), PAQUET // 8 + 1):
        s = slice(a, a + PAQUET // 8 + 1)
        i = np.flatnonzero(cellules(dirs[s] / 32767, dist[s] / 65535) != cel[s])
        autres.append((rang[a + i].astype(np.int64), np.asarray(cel[s])[i]))
    r, c = (np.concatenate(x) for x in zip(*autres))
    o = np.argsort(r)
    e = Ecrire(d, 'cellules_autres', 'rang:u32:ecarts cellule:u32', True)
    e.ajouter(r[o], c[o])
    note('cellules gardées telles quelles : %d' % e.clore())
    dirs, e, m = np.array(dirs), Ecrire(d, 'directions', 'axe:u16', par=3), Ecrire(d, 'groupes_directions', 'axe:u16', True, 3)
    n = np.diff(LI.ouvrir('groupe_debut')[:].astype(np.int64))
    for g0, g1, _, _, _, ligne in _ranges(LI, rang):
        _patienter(LR)
        x = dirs[ligne]
        e.ajouter(x.ravel().view(np.uint16))
        m.ajouter(direction_moyenne(x, n[g0:g1]).ravel().view(np.uint16))
    e.clore()
    m.clore()


def direction_moyenne(dirs, n):
    """dirs : les directions (trois entiers signés, 32767 pour 1) de n[0] publications, puis de n[1]… -> une direction par groupe : leur somme, ramenée à la longueur 1 ;
    0, 0, 0 pour un groupe vide ou dont la somme est nulle. Sommes entières exactes, puis racine et division : les mêmes octets sur toute machine."""
    import numpy as np
    a = np.concatenate([np.zeros((1, 3), np.int64), np.cumsum(dirs, axis=0, dtype=np.int64)])
    f = np.cumsum(n)
    s = (a[f] - a[f - n]).astype(np.float64)
    l = np.sqrt((s * s).sum(axis=1, keepdims=True))
    return np.rint(s / np.where(l == 0, 1, l) * 32767).astype(np.int16)


def prevu(centres, prevision, g):
    """Le code attendu au centre de ces groupes : dans l'édition, seul l'écart est rangé."""
    import numpy as np
    return np.clip(centres[g].astype(np.int64) * prevision + (1 << 19) >> 20, -127, 127).astype(np.uint8)


def _groupes(LR, ML, d, rang):
    import numpy as np
    M, LI = ML
    o = lambda x: np.asarray(LI.ouvrir('groupe_' + x)[:])
    centres, D = o('centre').astype('<f4'), LI.lire_etat()['D']
    with np.load(M.F_RED) as z:
        echelle = z['echelle'].astype(np.float64)
    c16 = np.rint(centres * np.float32(4096)).astype(np.int64)
    assert np.abs(c16).max() < 1 << 15 and centres.shape[1] == D
    reps = o('reps').astype(np.int64)
    ou = reps != 0xFFFFFFFF
    reps[ou] = rang[reps[ou]]
    for nom, champs, base, par, x in (
            ('axes', 'prevision:u32', True, 1, [np.rint(7 / 8 / 4096 / echelle * (1 << 20))]),                     # 7/8 : ce qui laisse les plus petits écarts
            ('groupes', 'n:u32 nq:u32 d:u16 theme:u16 part:u8 ' + ' '.join(['an%d:u8' % i for i in (1, 2, 3)] + ['%s%d:u32' % (x, i) for x in ('cat', 'cat_q') for i in range(8)]), True, 1,
             [np.diff(o('debut')), o('nq'), o('d'), o('theme'), o('theme_part'), *o('an').T, *o('cat').T, *o('cat_q').T]),
            ('groupes_centres', 'axe:u16', True, D, [c16.ravel()]), ('groupes_vecteurs', 'axe:u32', False, D, [centres.ravel().view('<u4')]),
            ('groupes_voisins', 'voisin:u32 ressemblance:u16 liens:u32', False, o('voisins').shape[1], [o('voisins').ravel(), o('sims').astype('<f2').ravel().view('<u2'), o('liens').ravel()]),
            ('groupes_representants', 'rang:u32', False, reps.shape[1], [reps.ravel()])):
        e = Ecrire(d, nom, champs, base, par)
        e.ajouter(*x)
        e.clore()


def _codes(LR, ML, d, rang):
    """Les codes de sens, et à part ceux de la zone du centre, rangés par distance."""
    import numpy as np
    M, LI = ML
    codes, dist, D = LI.ouvrir('tri_code'), LI.ouvrir('tri_d'), LI.lire_etat()['D']
    with np.load(M.F_RED) as z:
        m = np.rint(7 / 8 / 4096 / z['echelle'].astype(np.float64) * (1 << 20)).astype(np.int64)
    centres, seuil = np.rint(LI.ouvrir('groupe_centre')[:] * np.float32(4096)).astype(np.int64), int(D_ZONE * 65535)
    e, debut, zone = Ecrire(d, 'codes', 'axe:u8', par=D), LI.ouvrir('groupe_debut')[:], []
    for g0, g1, a, b, place, _ in _ranges(LI, rang):
        _patienter(LR)
        x, dd = np.zeros((b - a, D), dtype=np.uint8), np.asarray(dist[a:b])
        x[place] = np.asarray(codes[a:b]).view(np.uint8)
        x -= np.repeat(prevu(centres, m, np.arange(g0, g1)), np.diff(debut[g0:g1 + 1]), axis=0)
        e.ajouter(x.ravel())
        i = np.flatnonzero(dd <= seuil)
        zone.append((a + place[i], dd[i], x[place[i]]))
    e.clore()
    r, dd, x = (np.concatenate(y) for y in zip(*zone))
    del zone
    o = np.lexsort((r, dd))
    e = Ecrire(d, 'zone', 'd:u16:ecarts rang:u32')
    e.ajouter(dd[o], r[o])
    note('zone du centre (d ≤ %.2f) : %d publications' % (D_ZONE, e.clore()))
    e = Ecrire(d, 'zone_codes', 'axe:u8', par=D)
    for a in range(0, len(o), 100_000):
        e.ajouter(x[o[a:a + 100_000]].ravel())
    e.clore()


def _lignes_echantillon(n):
    """Celles de langage.Briques.echantillon."""
    import numpy as np
    return np.unique(np.linspace(0, n - 1, min(n, 200000)).astype(np.int64))


def _rangs_echantillon(d, rang):
    e = Ecrire(d, 'echantillon_rangs', 'rang:u32', True)
    e.ajouter(rang[_lignes_echantillon(len(rang))])
    e.clore()


def _comptes(LR, ML, d):
    """L'échantillon où SONDE mesure ce qu'un filtre laisse, les publications par année, et les comptes des mots."""
    import numpy as np
    M, LI = ML
    oa = {x: np.load(os.path.join(M.MOTEUR, 'oa', x + '.npy'), mmap_mode='r') for x in ('d', 'an', 'cat', 'cites')}
    n = len(oa['d'])
    L = _lignes_echantillon(n)
    e = Ecrire(d, 'echantillon', 'd:u16 an:u8 cat:u8 cites:u8', True)
    e.ajouter(*(np.asarray(v[L]) for v in oa.values()))
    e.clore()
    e = Ecrire(d, 'echantillon_directions', 'axe:u16', True, 3)
    e.ajouter(np.ascontiguousarray(np.load(os.path.join(M.MOTEUR, 'oa', 'dir.npy'), mmap_mode='r')[L]).ravel().view(np.uint16))
    e.clore()
    e = Ecrire(d, 'annees', 'n:u32', True)
    e.ajouter(sum(np.bincount(np.asarray(oa['an'][a:a + PAQUET]), minlength=256) for a in range(0, n, PAQUET)))
    e.clore()
    c, e = LI.ouvrir('richesse_comptes'), Ecrire(d, 'mots_comptes', 'n:u32', True)
    for a in range(0, len(c), PAQUET):
        e.ajouter(np.asarray(c[a:a + PAQUET]))
    e.clore()


def _pieces(LR, ML, d):
    """Les petits fichiers que le moteur lit tels quels. La carte et l'élève sans ce qui ne sert pas à lire une question ; les vecteurs des mots de l'élève
    à part, quatre mots par bloc."""
    import numpy as np
    import torch
    M, LI = ML
    k, el = (torch.load(f, weights_only=True, map_location='cpu', mmap=True) for f in (M.F_CARTE, M.F_ELEVE_PT))
    mots = el['etat']['mots.weight']
    e = Ecrire(d, 'eleve_mots', 'valeur:u32', par=mots.shape[1])
    for a in range(0, len(mots), 4096):
        e.ajouter(mots[a:a + 4096].float().numpy().astype('<f4').ravel().view('<u4'))
    e.clore()
    del el['etat']['mots.weight']
    dates = {nom: lire_json(M.MOTEUR, nom, 'index.json').get('date') for nom in M.COUCHES if os.path.exists(os.path.join(M.MOTEUR, nom, 'index.json'))}
    pieces = [('carte.npz', M.F_CARTE, archive_de_poids({x: v for x, v in k.items() if not x.startswith('ancres_') and x != 'mesures'}, {})),
              ('eleve.npz', M.F_ELEVE_PT, archive_de_poids({x: v for x, v in el.items() if x in ('etat', 'themes', 'vocabulaire', 'dim')}, {'etat/mots.weight': tuple(mots.shape)})),
              ('couches.json', M.F_RED, en_json(dates))]
    for nom, f in (('reduction.npz', M.F_RED), ('themes.json', M.F_THEMES), ('adaptateur.npz', M.F_ADAPT), ('liens/etat.json', LI.F_ETAT), ('liens/etalon_d.npz', LI.fichier('etalon_d', '.npz'))):
        with open(f, 'rb') as x:
            pieces.append((nom, f, x.read()))
    regions = os.path.join(os.path.dirname(M.MOTEUR), 'tuiles', 'etiquettes.json')      # les noms des régions de la carte et leur vraie place, pour qui la dessine ; le moteur ne les lit pas
    if os.path.exists(regions):
        pieces.append(('etiquettes.json', regions, en_json([dict({k: v for k, v in x.items() if k != 'code'}, nom=titre_montre(x['nom'])) for x in lire_json(regions)])))
    for nom, _, o in pieces:
        if re.search(rb'[A-Za-z]:[\\/]', o) and not nom.endswith('.npz'):
            sys.exit('%s porte un chemin de cette machine : rien n\'est gardé' % nom)
    e = Ecrire(d, 'pieces', 'nom:texte date:texte empreinte:texte octets:u32', True)
    e.ajouter(*zip(*((nom.encode(), M.date_fichier(f).encode(), hashlib.sha256(o).hexdigest().encode(), len(o)) for nom, f, o in pieces)))
    e.clore()
    e = Ecrire(d, 'pieces_octets', 'octet:u8', True)
    e.ajouter(np.frombuffer(b''.join(o for _, _, o in pieces), np.uint8))
    e.clore()


DITS = ('nom', 'licence', 'mention', 'adresse', 'lue', 'phrase', 'raison')      # ce qu'une liste de sources dit de chacune, et la table « sources » après elle
INVISIBLES = re.compile('[\x00-\x1f\x7f-\x9f\u2028-\u202e\u2066-\u2069]')      # ce qui coupe une ligne ou en change le sens


def lire_sources(chemin):
    """La liste des sources admises (sa forme : FORMAT.md, partie 9). Rend ce qu'elle dit, et son empreinte. La moindre faute arrête : rien n'entre sur une liste douteuse."""
    refuser = lambda texte, *a: sys.exit('liste des sources refusée : ' + texte % a)

    def sans_double(paires):
        return dict(paires) if len(dict(paires)) == len(paires) else refuser('une clé y est écrite deux fois (parmi %s)', ', '.join(k for k, _ in paires)[:200])
    try:
        with open(chemin, 'rb') as f:
            o = f.read()
    except OSError:
        refuser('« %s » ne se lit pas', chemin)
    try:
        x = json.loads(o.decode('utf-8'), object_pairs_hook=sans_double)
    except (ValueError, RecursionError):
        refuser('ce n\'est pas du JSON')
    if not isinstance(x, dict) or x.get('forme') != 1 or [type(x.get(k)) for k in ('openalex', 'sources', 'adresses_ecartees')] != [dict, dict, list]:
        refuser('il lui faut « forme » (1), « openalex », « sources » et « adresses_ecartees »')
    if not all(isinstance(h, str) and re.fullmatch('[a-z0-9.-]{3,200}', h) for h in x['adresses_ecartees']):
        refuser('« adresses_ecartees » : des noms de sites, en minuscules, sans « https:// »')
    if 'openalex' in x['sources']:
        refuser('« openalex » nomme déjà la couche des publications')
    for cle, s in [('openalex', dict(x['openalex'], admise=True))] + list(x['sources'].items()):
        if not re.fullmatch(r'[\w.\-]{1,80}', cle, re.ASCII):
            refuser('« %s » ne peut pas être le nom d\'une source', cle[:80])
        if not isinstance(s, dict) or type(s.get('admise')) is not bool or not set(s) <= {'admise', *DITS}:
            refuser('« %s » : « admise » (vrai ou faux), puis %s, et rien d\'autre', cle, ', '.join(DITS))
        if not all(isinstance(s.get(k, ''), str) and len(s.get(k, '')) <= 1000 and not INVISIBLES.search(s.get(k, '')) for k in DITS):
            refuser('« %s » : chaque texte tient sur une ligne, en 1 000 signes au plus', cle)
        for k in ('nom', 'licence', 'adresse', 'lue', 'phrase') if s['admise'] else ('nom', 'raison'):
            if not s.get(k, '').strip() or k == 'adresse' and not re.match('https?://[^/]', s[k]) or k == 'lue' and not _jour(s[k]):
                refuser('« %s » : %s sans « %s », ou mal écrit', cle, 'admise' if s['admise'] else 'laissée dehors', k)
    return dict(x, empreinte=empreinte(o))


def _sources(M, d, liste):
    """Écrit les tables « sources » et « moissons_origine ». Rend les lignes de moissons.parquet qui entrent : leur source est admise, et leur adresse n'est pas écartée."""
    import numpy as np
    import pyarrow as pa
    import pyarrow.compute as pc
    import pyarrow.parquet as pq
    cles, dites, lues = ['openalex'] + list(liste['sources']), [liste['openalex']] + list(liste['sources'].values()), []
    admise, ici = [True] + [s['admise'] for s in liste['sources'].values()], {x: i for i, x in enumerate(cles) if i}
    chez = r'(?i)^\s*([a-z][a-z0-9+.\-]*:)?[/\\]*([^/?#\\]*@)?(%s)\.?(:[0-9]*)?([/?#\\\s]|$)' % '|'.join(x.replace('.', r'\.') for x in liste['adresses_ecartees'] or ['-'])
    for b in pq.ParquetFile(M.F_MOISSONS).iter_batches(200_000, columns=['fichier', 'url']):
        f = b.column('fichier').cast(pa.string()).fill_null('').dictionary_encode()
        for x in f.dictionary.to_pylist():
            if x not in ici:                                     # récoltée, et pas dans la liste : dehors, et c'est dit
                ici[x] = len(cles)
                cles, dites, admise = cles + [x], dites + [{'nom': x or '(sans nom)', 'raison': 'absente de la liste des sources admises'}], admise + [False]
                note('source « %s » absente de la liste : ses fiches restent dehors' % x)
        s = np.array([ici[x] for x in f.dictionary.to_pylist()], np.uint16)[f.indices.to_numpy()]
        lues.append((s, np.array(admise)[s] & ~pc.match_substring_regex(b.column('url').cast(pa.string()).fill_null(''), chez).to_numpy(zero_copy_only=False)))
    s, entre = (np.concatenate(x) for x in zip(*lues))
    dedans, dehors = (np.bincount(s[x], minlength=len(cles)) for x in (entre, ~entre))
    vides = [x for x, a, b in zip(cles[1:], dedans[1:], dehors[1:]) if not a + b]
    if vides or not entre.any():
        sys.exit('liste des sources refusée : %s' % ('aucune fiche n\'est admise' if not vides else 'aucune fiche ne vient de : ' + ', '.join(vides)))
    dedans[0] = len(np.load(os.path.join(M.MOTEUR, 'oa', 'd.npy'), mmap_mode='r'))
    e = Ecrire(d, 'sources', 'cle:texte admise:u8 dedans:u32 dehors:u32 ' + ' '.join(x + ':texte' for x in DITS), True)
    e.ajouter([x.encode('utf-8') for x in cles], admise, dedans, dehors, *([x.get(k, '').encode('utf-8') for x in dites] for k in DITS))
    e.clore()
    garde = np.flatnonzero(entre)
    e = Ecrire(d, 'moissons_origine', 'numero:u32:ecarts source:u16')
    e.ajouter(garde, s[garde])
    e.clore()
    ecrire(os.path.join(d, 'liste_sources.tmp.json'), en_json({'empreinte': liste['empreinte'], 'valeurs': {
        'fiches_dehors': int(dehors.sum()), 'sources_dehors': admise.count(False), 'liste_des_sources': int(liste['empreinte'][:14], 16), 'openalex_cc0_lue': _jour(liste['openalex']['lue'])}}))
    note('fiches récoltées : %d entrent, %d restent dehors (%d sources)' % (len(garde), dehors.sum(), admise.count(False)))
    return garde, len(s)


def poser_sources(d, racine, ecrit=True):
    """SOURCES.md : ce que l'édition doit à ses sources, une ligne pour chacune, d'après la table « sources ». Rend vrai s'il était déjà là, tel quel."""
    if 'sources' not in racine.tables:
        return True
    s = Lecteur(d, racine).entiere('sources')
    controler_sources(racine, s)
    s = [dict(zip(s, x)) for x in zip(*(v.tolist() if hasattr(v, 'tolist') else v.to_pylist() for v in s.values()))]
    propre = lambda x: re.sub(r'\s+', ' ', INVISIBLES.sub(' ', x or '')).replace('<', '&lt;').strip()      # elle peut venir d'un inconnu
    texte = ['# Sources de l\'édition « %s »' % racine.nom, '',
             'Écrit par `portable.py` d\'après la table `sources` de l\'édition. Pour chaque source admise : son nom, sa licence, la mention qu\'elle demande, la page où sa licence a été lue.', '']
    texte += ['- **%s** (`%s`, %s %s) — %s.%s %s (lue le %s)' % (propre(x['nom']), propre(x['cle']), milliers(x['dedans']), 'publications' if x['cle'] == 'openalex' else 'fiches', propre(x['licence']).rstrip('.'),
                                                                  ' ' + propre(x['mention']).rstrip('.') + '.' if x['mention'] else '', propre(x['adresse']), propre(x['lue'])) for x in s if x['admise']]
    dehors = [x for x in s if x['dehors']]
    if dehors:
        texte += ['', '## Restées dehors', '', '%s fiches de la carte entière ne sont pas dans cette édition. Une fiche qui manque ici n\'est pas absente du cosmos.' % milliers(sum(x['dehors'] for x in dehors)), '']
        texte += ['- `%s` : %s fiches — %s' % (propre(x['cle']), milliers(x['dehors']), propre(x['raison']) or 'à une adresse écartée') for x in dehors]
    o, f = '\n'.join(texte + ['']).encode('utf-8'), os.path.join(d, 'SOURCES.md')
    if os.path.exists(f):
        with open(f, 'rb') as x:
            if x.read() == o:
                return True
    if ecrit:
        ecrire(f, o)
    return False


def sources():
    """La table « sources » de chaque édition installée, une ligne de JSON chacune ; SOURCES.md est refait s'il manque."""
    for d in editions():
        r = lire_racine(d)
        poser_sources(d, r)
        s = Lecteur(d, r).entiere('sources') if 'sources' in r.tables else {}
        print(json.dumps({'edition': r.nom, 'empreinte': r.empreinte, **{k: r.valeurs.get(k) for k in ('fiches_dehors', 'sources_dehors')}, 'liste_des_sources': '%014x' % r.valeurs.get('liste_des_sources', 0),
                          'sources': [dict(zip(s, x)) for x in zip(*(v.tolist() if hasattr(v, 'tolist') else v.to_pylist() for v in s.values()))]}, ensure_ascii=False))
    if not editions():
        print(AUCUNE % nom_python(), file=sys.stderr)
    return bool(editions())


def _petite_couche(LR, ML, d, nom, liste=None):
    """Les sujets, ou les fiches récoltées que la liste des sources admet : une ligne par texte, dans l'ordre de leurs numéros."""
    import numpy as np
    import pyarrow.parquet as pq
    import pyarrow as pa
    M, _ = ML
    base, c = nom == 'sujets', {x: np.load(os.path.join(M.MOTEUR, nom, x + '.npy')) for x in ('id', 'd', 'cat', 'an', 'theme', 'cites', 'ex', 'dir', 'code', 'cellule')}
    from outils import cellules
    if not (c['id'] == np.arange(len(c['id']))).all():
        sys.exit('%s : numéros inattendus ; rien n\'est gardé' % nom)
    if not base:
        garde, n = _sources(M, d, liste)
        if n != len(c['id']):
            sys.exit('%s : textes en trop ou en moins ; rien n\'est gardé' % nom)
        la, c = np.zeros(n, bool), {x: v[garde] for x, v in c.items()}
        la[garde] = True
        np.save(os.path.join(d, 'moissons_garde.tmp.npy'), garde)

    def fiches(a=0):
        for b in pq.ParquetFile(M.F_MOISSONS).iter_batches(20_000, columns=['titre', 'url', 'type_source']):
            b, a = b.filter(pa.array(la[a:a + len(b)])), a + len(b)
            yield [b.column(x).to_pylist() for x in ('titre', 'url', 'type_source')]
    autres = np.flatnonzero(cellules(c['dir'] / 32767, c['d'] / 65535) != c['cellule'])
    textes = ('titre:texte ref:texte', [lire_json(M.MOTEUR, nom, 'titres.json')[x] for x in ('noms', 'refs')]) if base else (
        'titre:texte url:texte type_source:texte', None)
    for table, champs, dans_base, par, x in (
            (nom, 'd:u16 cat:u8 an:u8 theme:u16 cites:u8 ex:u16', base, 1, [c[x] for x in ('d', 'cat', 'an', 'theme', 'cites', 'ex')]), (nom + '_codes', 'axe:u8', base, c['code'].shape[1], [c['code'].ravel().view(np.uint8)]),
            (nom + '_directions', 'axe:u16', base, 3, [c['dir'].ravel().view(np.uint16)]), (nom + '_cellules', 'rang:u32:ecarts cellule:u32', True, 1, [autres, c['cellule'][autres]])):
        e = Ecrire(d, table, champs, dans_base, par)
        e.ajouter(*x)
        e.clore()
    e, en = Ecrire(d, nom + '_textes', textes[0], base), lambda l: [None if x is None else x.encode('utf-8') for x in l]
    touches, vus = {}, 0
    for l in [textes[1]] if base else fiches():
        titres, *autres = map(en, l)
        e.ajouter(_retirer(titres, vus, touches), *autres)
        vus += len(titres)
    ecrire(os.path.join(d, nom + '_retires.tmp.json'), en_json([[r, touches[r]] for r in sorted(touches)]))
    if e.clore() != len(c['id']):
        sys.exit('%s : textes en trop ou en moins ; rien n\'est gardé' % nom)


def _mots_montres(LI, touches):
    """(case << 32 | rang) de chaque mot des titres montrés de cette liste [(rang, titre)], en ordre croissant : les mêmes mots que l'index de la carte (liens.paires_titres)."""
    import numpy as np
    if not touches:
        return np.zeros(0, np.uint64)
    textes = [t.encode('utf-8') for _, t in touches]
    k = LI.paires_titres(np.frombuffer(b''.join(textes), np.uint8), np.array([len(t) for t in textes], np.int64), 0, np.ones(LI.CASES_MOTS, bool))[1]
    return np.sort(k & np.uint64(0xFFFFFFFF << 32) | np.array([r for r, _ in touches], np.uint64)[(k & np.uint64(0xFFFFFFFF)).astype(np.int64)])


def _mots(LR, ML, d, rang):
    """Pour chaque case de mot, les publications dont le titre le porte (rangs croissants) et le nombre de mots de ce titre. Un titre dont une adresse mail ou un numéro a
    été retiré n'y est que sous les mots du titre montré : sous les autres, on devinerait ce qui a été retiré, un prénom ou un domaine à la fois."""
    import numpy as np
    M, LI = ML
    rang, nombre, taille, bloc = np.asarray(rang), LI.ouvrir('mots_nombre')[:], LI.ouvrir('mots_taille'), LI.ouvrir('mots_bloc')[:]
    liste = np.memmap(LI.fichier('mots_liste', '.bin'), np.uint8, 'r')
    e1, e2, vus, partis = Ecrire(d, 'mots_listes', 'rang:u32:ecarts nombre:u8'), Ecrire(d, 'mots_debuts', 'debut:u64:ecarts'), 0, 0
    touches, touche = lire_json(d, 'titres_retires.tmp.json'), np.zeros(len(rang), dtype=bool)
    touche[np.array([r for r, _ in touches], np.int64)], montres = True, _mots_montres(LI, touches)
    for b0, b1 in _intervalles(np.diff(bloc), max(PAQUET * 2, 1)):
        _patienter(LR)
        c0, c1 = b0 * LI.BLOC_MOTS, b1 * LI.BLOC_MOTS
        x = LI.lire_morceau(np.arange(c0, c1, dtype=np.uint32), np.asarray(taille[c0:c1]), np.asarray(liste[bloc[b0]:bloc[b1]]))
        l = (x & np.uint64(0xFFFFFFFF)).astype(np.int64)
        x = x & np.uint64(0xFFFFFFFF << 32) | rang[l].astype(np.uint64)
        t = np.flatnonzero(touche[(x & np.uint64(0xFFFFFFFF)).astype(np.int64)])
        t = t[~np.isin(x[t], montres)]
        x, l, partis = np.delete(x, t), np.delete(l, t), partis + len(t)
        n = np.bincount((x >> np.uint64(32)).astype(np.int64) - c0, minlength=c1 - c0)
        o = np.argsort(x)
        e1.ajouter((x[o] & np.uint64(0xFFFFFFFF)).astype(np.uint32), nombre[l[o]])
        e2.ajouter(vus + np.cumsum(n) - n)
        vus += len(x)
    e2.ajouter([vus])
    assert e1.clore() == vus == LI.etat_mots(LI.lire_etat())['paires'] - partis
    e2.clore()
    note('mots_listes : %d mots laissés de côté, qui ne sont plus dans le titre montré' % partis)


def _titres_exacts(LR, ML, d, rang):
    """La table des titres de liens.py, avec des rangs ; dans une même clé, les plus citées d'abord, puis le plus petit numéro W.
    Un titre dont une adresse mail a été retirée y est sous la clé de son nouveau texte."""
    import numpy as np
    M, LI = ML
    debut, empreintes, lignes = (LI.ouvrir(x) for x in LI.TITRES)
    B, retires, ailleurs = (len(debut) - 1).bit_length() - 1, lire_json(d, 'titres_retires.tmp.json'), []
    cles, rangs = LI.cles_textes([t for _, t in retires]) >> np.uint64(48 - B), np.array([r for r, _ in retires], np.int64)
    for a in range(0, len(rang) if len(rangs) else 0, PAQUET):   # leurs lignes d'origine, dans l'ordre de leurs rangs
        x = np.asarray(rang[a:a + PAQUET]).astype(np.int64)
        ailleurs.append(a + np.flatnonzero(rangs[np.minimum(np.searchsorted(rangs, x), len(rangs) - 1)] == x))
    ailleurs = np.concatenate(ailleurs + [np.zeros(0, np.int64)])
    ailleurs, seaux = ailleurs[np.argsort(np.asarray(rang[ailleurs]))], (cles >> np.uint64(16)).astype(np.int64)
    gidx, cites, debut = np.load(os.path.join(LR.SORTIE, 'places_gidx.npy')), np.load(os.path.join(M.MOTEUR, 'oa', 'cites.npy')), debut[:].astype(np.int64)
    e, combien = Ecrire(d, 'titres_exacts', 'empreinte:u16 rang:u32'), []
    for s0, s1 in _intervalles(np.diff(debut), PAQUET):
        _patienter(LR)
        a, b = int(debut[s0]), int(debut[s1])
        l, x = np.asarray(lignes[a:b]).astype(np.int64), np.asarray(empreintes[a:b])
        seau = np.repeat(np.arange(s0, s1), np.diff(debut[s0:s1 + 1]))
        assert ((np.diff(x.astype(np.int64)) >= 0) | (np.diff(seau) > 0)).all()
        reste, ici = ~np.isin(l, ailleurs), (seaux >= s0) & (seaux < s1)
        l, x, seau = (np.concatenate([u[reste], v[ici]]) for u, v in ((l, ailleurs), (x, (cles & np.uint64(0xFFFF)).astype(x.dtype)), (seau, seaux)))
        o = np.lexsort((gidx[l], -cites[l].astype(np.int64), x, seau))
        e.ajouter(x[o], rang[l[o]])
        combien.append(np.bincount(seau - s0, minlength=s1 - s0))
    assert e.clore() == debut[-1]
    e = Ecrire(d, 'titres_debuts', 'debut:u32:ecarts')
    e.ajouter(np.concatenate([[0], np.cumsum(np.concatenate(combien))]))
    e.clore()


def _melanger(x):
    """Une empreinte de 64 bits par entier (splitmix64) : la somme ne dépend pas de l'ordre, et change dès qu'un entier change."""
    import numpy as np
    for k, m in ((30, 0xBF58476D1CE4E5B9), (27, 0x94D049BB133111EB)):
        x = (x ^ x >> np.uint64(k)) * np.uint64(m)
    return x ^ x >> np.uint64(31)


def _citations(LR, G, d, rang):
    """Ce que cite chaque publication, puis qui la cite, en rangs croissants. À chaque tour, la liste d'origine est lue en entier, dans l'ordre du disque, pour
    CITATIONS d'entre elles : prises au hasard, la carte demanderait des jours. Rien n'est gardé si les deux tables ne disent pas les mêmes couples."""
    import numpy as np
    rang, NP, sommes, tables = np.array(rang), len(rang), [], []
    for nom in ('cite', 'citee'):
        ptr, don = (np.load(os.path.join(LR.CIT, nom + x), mmap_mode='r') for x in ('_ptr.npy', '.npy'))
        assert len(ptr) == NP + 1 and int(ptr[-1]) == len(don)
        effectif = np.zeros(-(-NP // PORTION))
        for a in range(0, NP, PAQUET):
            r = rang[a:a + PAQUET]
            effectif += np.bincount(r // PORTION, np.diff(np.asarray(ptr[a:a + len(r) + 1])), len(effectif))
        effectif = effectif.astype(np.int64)
        e1, e2, vues, somme = Ecrire(d, nom, 'rang:u32:ecarts'), Ecrire(d, nom + '_debuts', 'debut:u64:ecarts'), 0, 0
        tables += [e1, e2]
        for b0, b1 in _intervalles(effectif, CITATIONS):
            _patienter(LR)
            r0, r1, n = b0 * PORTION, min(b1 * PORTION, NP), 0
            cle, lignes = np.empty(int(effectif[b0:b1].sum()), dtype=np.int64), np.zeros(r1 - r0, dtype=np.int64)
            for a in range(0, NP, PAQUET):
                r = rang[a:a + PAQUET].astype(np.int64)
                p, q = np.flatnonzero((r >= r0) & (r < r1)), np.asarray(ptr[a:a + len(r) + 1]).astype(np.int64)
                l = q[p + 1] - q[p]
                z = n + int(l.sum())
                if z > n:
                    x = np.asarray(don[q[0]:q[-1]])[np.repeat(q[p] - q[0] - (np.cumsum(l) - l), l) + np.arange(z - n)]
                    cle[n:z] = np.repeat(r[p] - r0, l) << 32 | rang[x].astype(np.int64)
                    lignes[r[p] - r0] = l
                n = z
            assert n == len(cle)
            cle.sort()
            for a in range(0, n, PAQUET):
                x = cle[a:a + PAQUET] + (r0 << 32)
                e1.ajouter(x & 0xFFFFFFFF)
                x = x.astype(np.uint64)
                somme += int(_melanger(x if nom == 'cite' else x << np.uint64(32) | x >> np.uint64(32)).sum())
            e2.ajouter(vues + np.cumsum(lignes) - lignes)
            vues += n
        e2.ajouter([vues])
        assert vues == len(don)
        sommes.append((vues, somme % 2 ** 64))
        note('%s : %d citations rangées' % (nom, vues))
    if sommes[0] != sommes[1]:
        sys.exit('« ce que cite » et « qui cite » ne disent pas les mêmes couples : rien n\'est gardé')
    for e in tables:
        e.clore()


def _version_du_graphe(LI):
    """Celle que liens.Index sert : la 2 dès qu'elle est finie et vérifiée."""
    g2 = LI.lire_etat()['etapes'].get('graphe2', {})
    return 2 if g2.get('fini') and g2.get('rappel') else 1


def _voisins_du_graphe(LI, g, g0, g1):
    """liens.Graphe.voisins de tous les points des groupes g0 à g1 − 1, d'un coup : un groupe entier a les mêmes groupes candidats."""
    import numpy as np
    a, b, K = int(g.debut[g0]), int(g.debut[g1]), g.K
    avant = a % LI.BLOC_GRAPHE                                   # points du même bloc, avant le premier voulu
    w = np.asarray(g.largeur[a - avant:b]).astype(np.int64)
    n = (K * w + 7) // 8
    ou, p0 = np.cumsum(n) - n, int(g.blocs[a // LI.BLOC_GRAPHE])
    blocs = np.arange(0, len(w), LI.BLOC_GRAPHE)
    if not np.array_equal(ou[blocs] + p0, g.blocs[(blocs + a) // LI.BLOC_GRAPHE]) or w.min(initial=1) < 1 or w.max(initial=1) > 57:
        sys.exit('graphe des voisins : largeurs et débuts des blocs ne s\'accordent pas ; rien n\'est gardé')
    octets = np.append(np.asarray(g.donnees[p0:p0 + int(n.sum())]), np.zeros(8, dtype=np.uint8))
    huit = np.ndarray(len(octets) - 7, dtype='>u8', buffer=octets.tobytes(), strides=(1,))       # les huit octets qui commencent à chaque octet
    ou, w = ou[avant:], w[avant:]
    bit = w[:, None] * np.arange(K)
    v = huit[ou[:, None] + (bit >> 3)].astype(np.uint64) << (bit & 7).astype(np.uint64)
    v = np.cumsum((v >> (64 - w)[:, None].astype(np.uint64)).astype(np.int64), axis=1)      # sa place parmi tous les points des groupes candidats
    cand = np.asarray(g.gv[g0:g1]).astype(np.int64)
    t = g.tailles[cand]
    fin, c = np.cumsum(t, axis=1), np.repeat(np.arange(g1 - g0), np.diff(g.debut[g0:g1 + 1]))
    pas = int(fin[:, -1].max()) + 1
    if len(v) and not (v[:, -1] < fin[c, -1]).all():
        sys.exit('graphe des voisins : un voisin hors de ses groupes candidats ; rien n\'est gardé')
    j = np.searchsorted((fin + np.arange(g1 - g0)[:, None] * pas).ravel(), v + c[:, None] * pas, side='right')
    return g.debut[cand.ravel()[j]] + v - (fin - t).ravel()[j]


def _proches(LR, ML, d, rang, couches):
    """Les seize voisins de chaque publication, puis ceux des sujets et des moissons quand la carte les a."""
    import numpy as np
    LI = ML[1]
    g = LI.Graphe(en_ram=False, version=_version_du_graphe(LI))
    vers = np.empty(g.n, dtype=np.uint32)                        # point rangé -> rang
    for _, _, a, b, place, _ in _ranges(LI, rang):
        vers[a:b] = a + place
    e = Ecrire(d, 'proches', 'ecart:u32', par=g.K)
    for g0, g1 in _intervalles(np.diff(g.debut), max(PAQUET // g.K, 1)):
        _patienter(LR)
        a, b = int(g.debut[g0]), int(g.debut[g1])
        moi = vers[a:b].astype(np.int64)
        r = np.sort(vers[_voisins_du_graphe(LI, g, g0, g1)].astype(np.int64), axis=1)
        x = np.empty_like(r)
        x[moi - a] = np.diff(r, axis=1, prepend=moi[:, None])
        e.ajouter((x & 0xFFFFFFFF).ravel())
    assert e.clore() == g.n * g.K
    for nom in couches:
        e = Ecrire(d, nom + '_proches', 'ecart:u32', par=g.K)
        v = np.load(LI.fichier(nom + '_voisins'))
        r = np.sort(np.asarray(rang)[v if nom == 'sujets' else v[np.load(os.path.join(d, 'moissons_garde.tmp.npy'))]].astype(np.int64), axis=1)
        e.ajouter(np.diff(r, axis=1, prepend=0).ravel())
        e.clore()


CITEES = ('cite', 'cite_debuts', 'citee', 'citee_debuts')
MOTS = ('mots_listes', 'mots_debuts', 'titres_exacts', 'titres_debuts')
SENS = ('axes', 'groupes', 'groupes_centres', 'groupes_directions', 'cellules_autres', 'echantillon', 'echantillon_directions', 'echantillon_rangs', 'annees', 'mots_comptes', 'pieces', 'pieces_octets') + tuple(
    'sujets' + x for x in ('', '_codes', '_directions', '_cellules', '_textes')) + ('moissons_cellules', 'sources', 'groupes_vecteurs', 'groupes_voisins', 'groupes_representants', 'reperes', 'directions', 'codes',
                                                                                     'zone', 'zone_codes', 'eleve_mots', 'moissons', 'moissons_codes', 'moissons_directions', 'moissons_textes', 'moissons_origine')
SOCLE = ('notions', 'notions_nombres', 'notions_sommes', 'themes', 'mots_rares', 'ordres', 'publications', 'numeros', 'listes', 'liens', 'dates', 'forts',
         'premiers_numeros', 'par_numero', 'etiquettes', 'etiquettes_debuts')


def _couche_de(table):
    """La petite couche dont cette table fait partie ; '' : aucune."""
    x = 'moissons' if table == 'sources' else table.split('_')[0]
    return x if x in ('sujets', 'moissons') else ''


def construire(nom, seulement=None, jusqua=LOTS[-1], sources=''):
    """Le socle, puis la recherche par le sens, table par table : une table finie n'est jamais refaite. L'édition n'apparaît sous son nom qu'une fois entière
    et scellée. seulement : ne faire que la table de ce nom, et celles qui viennent avec elle ; rien n'est scellé.
    jusqua : s'arrêter après ce lot ; l'édition est scellée jusque-là et se lit dans le dossier NOM.en_cours, où le lancement suivant ajoute les autres lots.
    sources : la liste des sources admises, sans laquelle aucune fiche récoltée n'entre."""
    import liens_reels as LR
    import numpy as np
    if not NOM.fullmatch(nom):
        sys.exit('nom d\'édition : minuscules sans accent, chiffres et tirets, 40 au plus')
    if not os.path.exists(os.path.join(LR.SORTIE, 'noeuds.parquet')):
        sys.exit('construire une édition demande les données complètes (brut/_cosmos/liens_reels). Pour s\'en servir : « installer ».')
    fini, d = os.path.join(EDITIONS, nom), os.path.join(EDITIONS, nom + '.en_cours')
    if os.path.exists(fini):
        sys.exit('l\'édition %s existe déjà : je n\'y touche pas' % fini)
    os.makedirs(d, exist_ok=True)
    LR.borner_memoire(MEMOIRE_MO)
    G, ML = LR.Graphe(), _moteur(LR)
    _memes_sources(LR, ML, d)
    rang = lambda: np.load(os.path.join(d, 'rang.tmp.npy'), mmap_mode='r')
    couches = [x for x in ('sujets', 'moissons') if ML and os.path.exists(os.path.join(ML[0].MOTEUR, x, 'index.json'))]
    mots = bool(ML) and all(f(ML[1].lire_etat()).get('fini') for f in (ML[1].etat_mots, ML[1].etat_titres))
    sens, voulus = [t for t in SENS if _couche_de(t) in ['', *couches]] if ML else [], LOTS[:LOTS.index(jusqua) + 1]
    liste, des_fiches = lire_sources(sources) if sources else None, [t for t in sens if _couche_de(t) == 'moissons']
    if des_fiches and 'sens' in voulus and seulement in (None, *des_fiches):      # avant toute étape : elles durent des heures
        if not faite(d, *des_fiches):
            liste or sys.exit('les fiches récoltées demandent la liste des sources admises : --sources LISTE.json (FORMAT.md, partie 9)')
        elif liste and lire_json(d, 'liste_sources.tmp.json')['empreinte'] != liste['empreinte']:
            sys.exit('la liste des sources a changé depuis l\'étape des fiches récoltées : effacer %s pour la refaire' % os.path.join(d, 'moissons.plan.npz'))
    du_sens = (((('reperes',), lambda: _reperes(LR, ML, d, rang())), (('directions', 'cellules_autres', 'groupes_directions'), lambda: _directions(LR, ML, d, rang())), (('codes', 'zone', 'zone_codes'), lambda: _codes(LR, ML, d, rang())),
                (tuple(t for t in SENS if t.startswith('groupes') and t != 'groupes_directions') + ('axes',), lambda: _groupes(LR, ML, d, rang())), (('echantillon', 'echantillon_directions', 'annees', 'mots_comptes'), lambda: _comptes(LR, ML, d)),
                (('echantillon_rangs',), lambda: _rangs_echantillon(d, rang())),
                (('pieces', 'pieces_octets', 'eleve_mots'), lambda: _pieces(LR, ML, d)))
               + tuple((tuple(t for t in SENS if _couche_de(t) == x), lambda x=x: _petite_couche(LR, ML, d, x, liste)) for x in couches)) if ML else ()
    citees = all(os.path.exists(os.path.join(LR.CIT, x + y)) for x in ('cite', 'citee') for y in ('.npy', '_ptr.npy'))
    des_mots = ((MOTS[:2], lambda: _mots(LR, ML, d, rang())), (MOTS[2:], lambda: _titres_exacts(LR, ML, d, rang()))) if mots else ()
    proches = ['proches'] if ML and ML[1].lire_etat()['etapes'].get('graphe', {}).get('fini') else []
    reliees = [x for x in couches if proches and os.path.exists(ML[1].fichier(x + '_voisins')) and ML[1].couche_accordee(x, ML[1].lire_etat())]
    proches += [x + '_proches' for x in reliees]
    du_socle = ((('publications', 'numeros', 'par_numero', 'premiers_numeros'), lambda: _publications(LR, G, d, ML)), (('listes',), lambda: _listes(LR, G, d, rang())), (('liens', 'dates'), lambda: _liens(LR, G, d)),
                          (('forts', 'ordres') + tuple('forts_%d' % Y for Y in LR.COUPURES), lambda: _forts(LR, G, d)),
                          (('notions', 'notions_nombres', 'notions_sommes', 'themes', 'mots_rares'), lambda: _notions(LR, G, d)), (('titres',), lambda: _titres(LR, G, d, rang())), (('etiquettes', 'etiquettes_debuts'), lambda: _etiquettes(LR, G, d, rang())))
    for lot, etapes in zip(voulus, (du_socle, du_sens, des_mots, ((CITEES, lambda: _citations(LR, G, d, rang())),) if citees else (),
                                    ((tuple(proches), lambda: _proches(LR, ML, d, rang(), reliees)),) if proches else ())):
        for tables, faire in etapes:
            if not faite(d, *tables) and seulement in (None, *tables):
                _patienter(LR)
                _de_la_place(d)
                t, Ecrire.secondes = time.time(), 0.0
                faire()
                note('%s : %.0f s, dont %.0f à comprimer et écrire' % (', '.join(tables), time.time() - t, Ecrire.secondes))
                _hebergeable(d)
    if seulement:
        return d if faite(d, seulement) else sys.exit('pas de table « %s » à construire' % seulement)
    valeurs = {'publications': G.N, 'notions': G.NN, 'themes': G.NT, 'voisins_forts': G.sq['tout'].shape[1], 'seuil': lire_json(LR.SORTIE, 'vocabulaire.json')['seuil'],
               'titres_sans_adresse': _combien(d, RETIREE, 'titres'), 'titres_sans_numero': _combien(d, NUMERO_RETIRE, 'titres'),
               'noms_sans_adresse': _combien(d, RETIREE, 'notions'), 'noms_sans_numero': _combien(d, NUMERO_RETIRE, 'notions'), **{'N%d' % Y: G.NY[Y] for Y in LR.COUPURES}}
    e = sceller(d, 'socle', valeurs, SOCLE + tuple('forts_%d' % Y for Y in LR.COUPURES) + ('titres',), (ENTETE + '\nnom %s\n' % nom).encode())
    if ML:
        i, m = ML[1].lire_etat(), ML[1].Mots()
        du_moteur = {'axes': i['D'], 'groupes_proches': ML[1].ouvrir('groupe_voisins').shape[1], 'zone': int(D_ZONE * 65535), 'graphe': _version_du_graphe(ML[1]), 'mots': m.total, 'mot_vide': m.vide,
                     'textes_sans_adresse': _combien(d, RETIREE, *couches), 'textes_sans_numero': _combien(d, NUMERO_RETIRE, *couches), **(lire_json(d, 'liste_sources.tmp.json')['valeurs'] if des_fiches and 'sens' in voulus else {})}
        del m
    for lot, la, v, tables in (('sens', ML, du_moteur if ML else {}, sens), ('mots', mots, {}, MOTS), ('citations', citees, {}, CITEES), ('seize_voisins', proches, {}, proches)):
        if la and lot in voulus:
            with open(os.path.join(d, 'racine.txt'), 'rb') as f:
                avant = f.read()
            e = sceller(d, lot, v, tables, avant)
    poser_sources(d, lire_racine(d))
    if jusqua != LOTS[-1]:
        note('édition « %s » jusqu\'au lot « %s », empreinte %s ; lisible avec COSMOS_PORTABLE=%s' % (nom, jusqua, e, d))
        return d
    del rang
    _hebergeable(d)
    for x in os.listdir(d):
        if x.endswith(('.tmp.npy', '.tmp.npz', '.tmp.json', '.plan.npz')):
            os.remove(os.path.join(d, x))
    LR.remplacer(d, fini)
    note('édition « %s », empreinte %s' % (nom, e))
    return fini


# ================================================================ installer
def telecharger(depot, dossier, voulus, suivi=lambda recus: None, a_voir=()):
    """[(nom, taille, SHA-256)] : ces fichiers entiers, comparés à leur empreinte. Reprend après une coupure ; un seul programme à la fois par fichier.
    suivi(octets reçus de ces fichiers-là) : appelé à chaque avancée ; ce qu'il lève arrête tout proprement. a_voir : ceux qui, déjà là, sont à comparer quand même."""
    faits, vif = 0, False                                        # vif : la liaison porte quatre morceaux à la fois ; lente, elle n'en finirait aucun
    for nom, taille, attendue in voulus:
        fini = os.path.join(dossier, nom)
        recu, verrou, refait, attendu = fini + '.recu', Verrou(fini + '.verrou'), False, False
        la = lambda: os.path.exists(fini) and taille_de(fini) == taille      # noqa: B023,E731
        while attendu or nom in a_voir or not la():              # l'empreinte, sous le verrou seulement : Windows ne remplace pas un fichier qu'un autre programme relit
            if not verrou.prendre():
                if not attendu:
                    note('%s : un autre programme le télécharge, je l\'attends' % nom)
                attendu = True
                suivi(faits + taille_de(recu))
                time.sleep(0.5)
                continue
            try:
                if la() and empreinte_fichier(fini) == attendue:      # l'autre vient de finir
                    break
                note('%s (%.1f Mo)' % (nom, taille / 1e6))
                dit = time.monotonic()
                with open(recu, 'ab') as f:
                    repris = a = f.tell() if f.tell() <= taille else f.truncate(0)
                    suivi(faits + a)
                    while a < taille:
                        depart, t = a, time.monotonic()
                        vague = [(nom, x, min(x + PLAGE_MAX, taille)) for x in range(a, min(a + (4 if vif else 1) * PLAGE_MAX, taille), PLAGE_MAX)]
                        for (_, _, fin), o in zip(vague, depot.plages(vague)):
                            f.write(o)
                            a += len(o)
                            if a != fin:                         # un dépôt en ligne a déjà redemandé trois fois ; un dossier n'en dira pas plus
                                impossible('%s est coupé là d\'où il vient : %d octets sur %d. La même commande reprendra ici.' % (nom, a, taille))
                        f.flush()
                        vif = (time.monotonic() - t) * PLAGE_MAX <= 60 * (a - depart)      # au moins un morceau par minute
                        suivi(faits + a)
                        if time.monotonic() - dit >= 60:
                            dit = time.monotonic()
                            note('%s : %.0f Mo sur %.0f' % (nom, a / 1e6, taille / 1e6))
                    os.fsync(f.fileno())
                if empreinte_fichier(recu) != attendue:
                    with open(recu, 'wb'):                       # vidé ; un fichier que Windows refuserait d'ôter serait relu sans fin
                        pass
                    if repris and not refait:                    # la faute est peut-être dans ce qui était gardé d'une autre fois : une fois de plus, depuis le début
                        note('%s : ce qui était déjà reçu est faux, je reprends depuis le début' % nom)
                        refait = True
                        continue
                    retirer(recu)
                    impossible('%s : empreinte différente de celle attendue. Fichier retiré ; relancer la commande.' % nom)
                nommer(recu, fini)
                break                                            # il vient d'être comparé
            finally:
                verrou.rendre()
        faits += taille


def installer(origine, voulue=None, tout=False, suivi=lambda faits, total: None):
    """Copie une édition depuis un dépôt en ligne ou un dossier : la base, ou tout. Chaque fichier doit avoir la taille et l'empreinte que dit la
    racine. Une coupure se reprend. (Rien à installer avant, pas même numpy.) Rend son dossier, ou lève InstallationImpossible (un disque plein ou qui refuse : OSError).
    voulue : l'empreinte attendue ; None : n'importe quelle édition est acceptée. suivi(octets bons déjà là, octets en tout) est appelé au départ, puis à chaque
    avancée ; ce qu'il lève arrête l'installation, qui se reprendra."""
    try:
        return _installer(origine, voulue, tout, suivi)
    except LectureImpossible as e:
        x = json.loads(str(e))
        raise InstallationImpossible('panne', x['erreur'], jusqua=x.get('jusqua')) from None


def _installer(origine, voulue, tout, suivi):
    depot = Depot(origine) if '://' in origine else Dossier(origine)
    n = depot.taille('racine.txt')
    if not 0 < n <= RACINE_MAX:
        raise InstallationImpossible('édition', 'racine.txt %s : ce n\'est pas une édition du cosmos. Rien n\'a été installé.' % ('trop grosse' if n else 'vide'))
    octets = depot.plage('racine.txt', 0, n)
    if voulue is not None and empreinte(octets) != voulue.lower():
        raise InstallationImpossible('édition', 'empreinte différente de celle attendue : ce dépôt contient une autre édition (%s). Rien n\'a été installé.' % empreinte(octets))
    try:
        r = Racine(octets)
    except ValueError as e:
        raise InstallationImpossible('édition', 'édition refusée : %s. Rien n\'a été installé.' % e) from None
    d = os.path.join(EDITIONS, r.nom)
    ici = lambda nom, fin='': os.path.join(d, nom + fin)      # noqa: E731
    avant = {f: o for f in ('racine.txt', 'racine.recue') if (o := lu_ou_rien(ici(f))) is not None}
    if not octets.startswith(avant.get('racine.txt', b'')):      # même nom : la même édition, ou celle d'avant un lot ajouté ; sinon refus
        raise InstallationImpossible('déjà', 'une autre édition « %s » est déjà dans %s : la déplacer d\'abord. Rien n\'a été installé.' % (r.nom, d))
    base = set(r.fichiers if tout else r.de_la_base())           # et ceux qu'une demande a mis là depuis : abîmés, eux aussi se réparent ici
    voulus = [x for k, x in r.fichiers.items() if k in base or os.path.exists(ici(x[0]))]
    if not isinstance(depot, Depot) and not all(x in voulus or os.path.exists(ici(x[0])) for x in r.fichiers.values()):
        raise InstallationImpossible('demande', 'un dossier ne se lit pas de loin : ajouter --tout. Rien n\'a été copié.')
    if not octets.startswith(avant.get('racine.recue', b'')):    # un essai manqué chez un autre dépôt : rien n'est installé, donc rien à garder ; ses morceaux ne serviraient à rien
        for x in r.fichiers.values():
            retirer(ici(x[0], '.recu'))
    presents = [x for x in voulus if os.path.exists(ici(x[0])) and taille_de(ici(x[0])) == x[1]]
    total, la = sum(x[1] for x in voulus), sum(x[1] for x in presents)
    suivi(la, total)                                             # avant de relire : ces octets-là ne viennent pas d'arriver
    # La taille ne suffit pas : un fichier abîmé la garde, et celui d'un autre dépôt peut l'avoir. Mais la même installation, coupée, n'a donné son nom à un fichier qu'après l'avoir comparé.
    if avant != {'racine.recue': octets} and not (isinstance(depot, Dossier) and os.path.isdir(d) and os.path.samefile(origine, d)):
        if la > 1e9:
            note('je relis les %.1f Go déjà là' % (la / 1e9))
        dit = time.monotonic()
        for x in list(presents):
            verrou = Verrou(ici(x[0], '.verrou'))
            if not verrou.prendre():                             # un autre programme s'en occupe : « telecharger » l'attendra, et comparera
                presents.remove(x)
                la -= x[1]
                continue
            try:
                if empreinte_fichier(ici(x[0])) != x[2]:
                    note('%s est abîmé : retiré, il sera repris' % x[0])
                    retirer(ici(x[0]))
                    presents.remove(x)
                    la -= x[1]
            except FileNotFoundError:                            # il vient de le retirer
                presents.remove(x)
                la -= x[1]
            finally:
                verrou.rendre()
            if time.monotonic() - dit > 5:                       # le même nombre, puisque rien n'arrive ; mais qui veut arrêter est entendu
                dit = time.monotonic()
                suivi(la, total)
    a_prendre = [x for x in voulus if x not in presents]
    if not any(os.path.exists(ici(x[0])) and taille_de(ici(x[0])) == x[1] for x in a_prendre):      # celui-là, un autre programme le tenait : pas comparé, ou pas retiré
        ecrire(ici('racine.recue'), octets)                      # elle dit que tout ce qui est là a été comparé : une coupure n'y fera pas revenir
    poids, place = sum(x[1] - min(x[1], taille_de(ici(x[0], '.recu'))) for x in a_prendre if taille_de(ici(x[0])) != x[1]), shutil.disk_usage(d).free
    if poids > place:
        raise InstallationImpossible('place', 'il faut %.1f Go, il reste %.1f Go sur ce disque : rien n\'a été téléchargé' % (poids / 1e9, place / 1e9), poids, place)
    la = total - sum(x[1] for x in a_prendre)
    suivi(la, total)
    telecharger(depot, d, a_prendre, lambda recus: suivi(la + recus, total), {x[0] for x in a_prendre})
    if all(os.path.exists(ici(x[0])) for x in r.fichiers.values()):
        retirer(ici('origine.json'))                             # tout est là : plus rien à lire de loin
    else:
        ecrire(ici('origine.json'), en_json({'adresse': origine}))
    try:
        poser_sources(d, r)                                      # jamais celui du dépôt, que l'empreinte ne couvre pas
    except ImportError:                                          # sans numpy : « portable.py sources » le fera
        pass
    if avant.get('racine.txt') != octets:
        ecrire(ici('racine.txt'), octets)
    retirer(ici('racine.recue'))
    return d


# ================================================================ ce qui est installé
def tailles():
    for d in editions():
        r = lire_racine(d)
        absents, faux = manque(d, r)
        ici = sum(o for f, o, _ in r.fichiers.values() if f not in absents)
        print('« %s » : %s ; empreinte %s' % (r.nom, r.dire(), r.empreinte))
        print('  sur ce disque : %.1f Mo sur %.1f%s' % (ici / 1e6, sum(x[1] for x in r.fichiers.values()) / 1e6, ' ; le reste est lu dans le dépôt' if absents else ''))
        c = os.path.join(d, 'cache.sqlite')
        if os.path.exists(c):
            print('  cache : %.1f Mo' % (os.path.getsize(c) / 1e6))
        for t in r.tables.values():
            x = [f for f in r.fichiers.values() if f[0].rsplit('_', 1)[0] == t.nom]
            print('  %-16s %9.1f Mo  %s' % (t.nom, sum(f[1] for f in x) / 1e6, 'de loin' if any(f[0] in absents for f in x) else 'ici'))
        if faux:
            print('  ABÎMÉS : ' + ', '.join(faux))
    if not editions():
        print(AUCUNE % nom_python())
    return bool(editions())


def verifier():
    """Relit tout ce qui est sur le disque : l'empreinte de chaque fichier, puis les règles de FORME dans chaque bloc. Rend vrai si tout est bon."""
    bon = bool(editions())
    for d in editions():
        r = lire_racine(d)
        absents, faux = manque(d, r)
        faux += [f for f, _, e in r.fichiers.values() if f not in absents + faux and empreinte_fichier(os.path.join(d, f)) != e]
        sans = absents if not os.path.exists(os.path.join(d, 'origine.json')) else []
        dit = 'ABÎMÉE : ' + ', '.join(['manque ' + x for x in sans] + faux) if faux or sans else None
        if not dit:
            try:
                dit = '%d fichiers bons sur le disque%s' % (len(r.fichiers) - len(absents), ', %d dans le dépôt, vérifiés à chaque lecture' % len(absents) if absents else '')
                loin = {r.fichiers[k][0] for k in r.fichiers} & set(absents)
                dit += ' ; %d blocs relus, tous à leur place' % controler_tout(Lecteur(d, r), lambda t: not loin & {r.fichiers[k][0] for k in r.fichiers_de(t)})
                if not poser_sources(d, r, False):
                    dit, faux = 'SOURCES.md manque ou a changé : « %s cosmos/portable.py sources » le refait' % nom_python(), [d]
            except LectureImpossible as e:
                dit, faux = json.loads(str(e))['erreur'], [d]
            except ImportError:
                dit += ' ; leur contenu n\'est pas relu : il faut numpy et pyarrow'
        bon &= not faux and not sans
        print('« %s » : %s' % (r.nom, dit))
    if not editions():
        print(AUCUNE % nom_python())
    return bon


def _permise(demande):
    """Une demande à liens_reels.py, écrite comme il les note : voir PERMIS."""
    if not (isinstance(demande, list) and 2 <= len(demande) <= 40 and all(isinstance(x, str) and len(x) <= 2000 for x in demande) and demande[0] in PERMIS):
        return False
    au_moins, au_plus, reglages = PERMIS[demande[0]]
    noms, reste, vus, tiret = [], list(demande[1:]), set(), False
    while reste:
        x = reste.pop(0)
        if tiret or not x.startswith('-'):
            noms.append(x)
        elif x == '--':
            tiret = True
        elif x not in reglages or x in vus:
            return False
        else:
            vus.add(x)
            r, v = reglages[x], None if reglages[x] is None else reste.pop(0) if reste else ''
            if r is float:
                bon = re.fullmatch(r'\d{1,12}(\.\d{1,17})?(e-?\d{1,2})?', v)
            elif r is str:
                bon = v and not v.startswith('-')
            elif r is not None:
                bon = v in r if isinstance(r[0], str) else re.fullmatch(r'\d{1,10}', v) and r[0] <= int(v) <= r[1]
            if r is not None and not bon:
                return False
    return au_moins <= len(noms) <= au_plus


def _impossible(cause, raison):
    """cause : « absente » : cette machine n'a pas de quoi rejouer (édition, bloc, réseau, trop à lire, temps) ; « refusée » : la preuve elle-même est en faute."""
    return {'verdict': 'impossible', 'cause': cause, 'raison': raison}


def _erreur_interne(e):
    return _impossible('absente', phrase_manque(e) or 'erreur du programme (%s : %s)' % (type(e).__name__, str(e)[:200]))


def rejouer(preuve, lectures=None):
    """Relance la demande d'une preuve. Rend {'verdict': 'identique' | 'différente' | 'impossible', …}."""
    try:
        return _rejouer(preuve, lectures)
    except LectureImpossible as e:                               # une édition installée qui ne s'ouvre pas : jamais « différente »
        return _impossible('absente', json.loads(str(e))['erreur'])
    except ModuleNotFoundError as e:
        return _erreur_interne(e)


def _rejouer(preuve, lectures):
    """La preuve peut venir d'un inconnu : elle ne donne ni adresse ni chemin ; l'édition se trouve par son empreinte parmi celles qui sont installées, et seules
    les demandes de lecture de PERMIS et de moteur.valider passent."""
    import liens_reels as LR
    p = preuve.get('preuve', preuve) if isinstance(preuve, dict) else {}
    if isinstance(p, dict) and isinstance(p.get('demande'), dict) and isinstance(p.get('edition'), str):
        return _rejouer_moteur(p, lectures)
    if not (isinstance(p, dict) and isinstance(p.get('demande'), list) and isinstance(p.get('edition'), str)):
        return _impossible('refusée', 'ce n\'est pas une preuve : il faut edition, demande et reponse')
    if not _permise(p['demande']):
        return _impossible('refusée', 'cette demande n\'est pas de celles qu\'une preuve peut porter (%s, et leurs réglages)' % ', '.join(PERMIS))
    for d in editions():
        for r in lire_racine(d).d_avant():
            if r.empreinte == p['edition']:
                G = ouvrir(LR, d, r)
                try:
                    x = LR.principal(p['demande'], G)
                except LectureImpossible as e:
                    return _impossible('absente', json.loads(str(e))['erreur'])
                except SystemExit as e:
                    return _impossible('refusée', 'la demande est refusée : %s' % e)
                except Exception as e:                           # noqa: BLE001 : rien de ce qu'un inconnu envoie ne doit passer pour « différente »
                    return _erreur_interne(e)
                if 'preuve' not in x:                            # une panne de lecture, rendue comme une erreur
                    return _impossible('absente', str(x.get('erreur')))
                if lectures:
                    ecrire(os.path.abspath(lectures), liste_lectures(r, G.lecteur.lectures()))
                ici = x['preuve']['reponse']
                return {'verdict': 'identique' if ici == p.get('reponse') else 'différente', 'attendue': p.get('reponse'), 'obtenue': ici, 'reponse': x}
    return _impossible('absente', 'aucune édition installée n\'a l\'empreinte %s' % p['edition'][:32])


def _rejouer_moteur(p, lectures):
    """La preuve d'une commande de moteur.py : la recherche est refaite avec les nombres qu'elle déclare. Que ces nombres soient ceux des textes n'est pas contrôlé."""
    if p.get('vecteurs') == {'nombre': 0, 'empreinte': empreinte(b'[]')}:      # une demande sans texte : rien à déclarer, la réponse ordinaire suffit
        p = dict(p, vecteurs=[])
    if not isinstance(p.get('vecteurs'), list):
        return _impossible('refusée', 'cette preuve ne porte pas les nombres de ses textes : refaire la demande avec --preuve FICHIER')
    d, r = next(((d, r) for d in editions() for r in lire_racine(d).d_avant() if r.empreinte == p['edition']), (None, None))
    if d is None:
        return _impossible('absente', 'aucune édition installée n\'a l\'empreinte %s' % p['edition'][:32])
    if 'sens' not in r.lots:
        return _impossible('absente', 'pas encore dans cette édition : chercher par le sens et par les mots')
    avant = os.environ.get('COSMOS_PORTABLE')
    os.environ['COSMOS_PORTABLE'] = d                            # le moteur choisit ses données en se chargeant
    try:
        import moteur as M
    finally:
        os.environ.pop('COSMOS_PORTABLE')
        os.environ.update({} if avant is None else {'COSMOS_PORTABLE': avant})
    if M.EDITION != os.path.abspath(d):
        return _impossible('absente', 'le moteur lit déjà autre chose dans ce programme : rejouer dans un nouveau')
    try:
        dem = M.valider(dict(p['demande'], preuve=True))
        if dem['commande'] == 'etat' or dem.get('relire'):
            raise ValueError('« etat » et « relire » ne se rejouent pas')
        m = M.Moteur(processeur=True, racine=r)
        m.edition.donner(p['vecteurs'])
        x = m.repondre(dem)
    except (SystemExit, ValueError, TypeError) as e:
        panne = next((y for y in (e, e.__context__) if isinstance(y, LectureImpossible)), None)
        return _impossible('absente', json.loads(str(panne))['erreur']) if panne else _impossible('refusée', 'la demande est refusée : %s' % e)
    except Exception as e:                                       # noqa: BLE001 : comme dans rejouer
        return _erreur_interne(e)
    if lectures:
        ecrire(os.path.abspath(lectures), liste_lectures(r, m.edition.lecteur.lectures()))
    ici = x.get('preuve', {}).get('reponse')
    return {'verdict': 'identique' if ici and ici == p.get('reponse') else 'différente', 'attendue': p.get('reponse'), 'obtenue': ici, 'reponse': x,
            'pas_controle': 'les nombres tirés des %d textes par le modèle de langue : déclarés par la preuve' % len(p['vecteurs']) if p['vecteurs'] else None}


# ================================================================ comparer aux données complètes
def tirages(G, operation, nombre, graine):
    """Des demandes au hasard : un tiers part d'une grosse notion, un tiers d'un couple lié, un tiers de n'importe où. Aucune n'est choisie."""
    import numpy as np
    rng = np.random.default_rng([graine, REJOUABLES.index(operation)])
    cle, noms, NN = lambda x: G.decrire([x])[0]['cle'], G.noeuds.column('nom'), G.NN
    grosses = np.flatnonzero(np.asarray(G.cpt) >= np.quantile(np.asarray(G.cpt), 0.95))
    for i in range(nombre):
        a, b = int(rng.choice(grosses)) if i % 3 == 0 else int(rng.integers(NN)), int(rng.integers(NN))
        if i % 3 == 1:                                           # b : un voisin de a, pour que les liens faits soient vus aussi
            v = np.asarray(G.sq['tout'][a])
            v = v[v != 0xFFFFFFFF]
            b = int(rng.choice(v)) if len(v) else b
        if i % 12 == 5:
            a, b = int(rng.integers(G.NT)), int(rng.integers(G.NT))
        if operation in ('lien', 'chaine'):
            yield [operation, cle(a), cle(b)]
        elif operation == 'voisins':
            yield ['voisins', cle(a), '--k', '10'] + (['--n-min', '1'] if i % 2 else [])
        elif operation in ('cite', 'citee'):                     # une fois sur trois, la plus citée de soixante-quatre ; une sur douze, un numéro qui n'y est sans doute pas
            p = rng.integers(int(G.N), size=64 if i % 3 == 0 else 1)
            yield [operation, 'W%d' % (int(G.numeros_de(p[[int(np.argmax(G.cites_de(p)))]])[0]) + (i % 12 == 7)), '--k', '10']
        elif operation == 'flux':
            yield ['flux', cle(a)] + ([cle(b)] if i % 4 else ['--k', '10'])
        elif operation in ('absents', 'absents_cit'):
            yield ([operation, cle(a), '--k', '10', '--taille-min', str(rng.choice([10, 50, 500]))] + (['--loin'] if i % 2 else [])
                   + (['--max-liens', '1'] if i % 5 == 0 else []) + (['--fige', str(rng.choice([2015, 2018, 2021]))] if i % 4 == 3 else [])
                   + (['--absence', str(rng.choice(['forte', 'faux']))] if operation == 'absents_cit' and i % 6 == 2 else []))
        else:
            nom = (noms[a].as_py() or 'x').lstrip('-') or 'x'
            yield ['trouver', nom if i % 2 else nom[:max(4, len(nom) // 2)], '--k', '5']


def difference(attendu, obtenu):
    """'' si l'édition a répondu comme les données complètes, sinon le premier écart. Une adresse mail ou un numéro de téléphone retirés d'un titre n'en sont pas un."""
    a, o = ({k: v for k, v in json.loads(en_json(r)).items() if k not in ('edition', 'preuve')} for r in (attendu, obtenu))

    def pareil(x, y, ou):
        if isinstance(x, dict) and isinstance(y, dict) and x.keys() == y.keys():
            return next((e for e in (pareil(x[k], y[k], ou + '.' + k) for k in x) if e), '')
        if isinstance(x, list) and isinstance(y, list) and len(x) == len(y):
            return next((e for e in (pareil(u, v, ou) for u, v in zip(x, y)) if e), '')
        return '' if type(x) is type(y) and (x == y or isinstance(x, str) and titre_montre(x) == y) else '%s : %s / %s' % (ou or 'réponse', str(x)[:80], str(y)[:80])
    return pareil(a, o, '')


def comparer(nom, nombre=1000, graine=1, operations=REJOUABLES, journal=None):
    """Les mêmes demandes aux données complètes et à l'édition. Rend {opération: Counter}. Une ligne par demande dans le journal, qui sert de reprise."""
    import liens_reels as LR
    G, E = LR.Graphe(), ouvrir(LR, os.path.join(EDITIONS, nom))
    deja, bilan = {}, {}
    if journal and os.path.exists(journal):
        with open(journal, encoding='utf-8') as f:
            for l in map(json.loads, f):
                if l['edition'] == E.racine.empreinte:
                    deja[json.dumps(l['demande'], ensure_ascii=False)] = l
    sortie = open(journal, 'a', encoding='utf-8') if journal else None
    for op in operations:
        bilan[op] = collections.Counter()
        for d in tirages(G, op, nombre, graine):
            l = deja.get(json.dumps(d, ensure_ascii=False))
            if l is None:
                _patienter(LR)
                t, rendu = [time.perf_counter()], []
                for g in (E, G):
                    try:
                        r = LR.principal(d, g)
                    except SystemExit as x:
                        r = json.loads(str(x))
                    rendu.append(r)
                    t.append(time.perf_counter())
                e = difference(rendu[1], rendu[0])
                l = {'edition': E.racine.empreinte, 'demande': d, 'verdict': 'DIFFÉRENTE' if e else 'identique', 'detail': e, 's_edition': round(t[1] - t[0], 4),
                     's_complete': round(t[2] - t[1], 4), **{k: v for k, v in rendu[0].get('preuve', {}).get('lectures', {}).items() if k != 'liste'}}
                if sortie:
                    sortie.write(json.dumps(l, ensure_ascii=False) + '\n')
                    sortie.flush()
            bilan[op][l['verdict']] += 1
            if l['verdict'] == 'DIFFÉRENTE':
                note(' '.join(d), '→', l['detail'])
        note('%s : %s' % (op, dict(bilan[op])))
    if sortie:
        sortie.close()
    return bilan


# ================================================================ ligne de commande
def une_empreinte(s):
    """« --empreinte "" » ne veut pas dire « sans empreinte » : c'est une variable vide, ou un copier-coller raté."""
    if not re.fullmatch('[0-9a-fA-F]{32}', s.strip()):
        raise argparse.ArgumentTypeError('une empreinte fait 32 signes, de 0 à 9 et de a à f')
    return s.strip()


def principal(argv):
    if {'-h', '--help'} & set(argv) or not argv:
        print(__doc__[__doc__.index('COMMANDES'):].strip())
        return 0
    liste = lambda s: tuple(x for x in s.split(',') if x)
    p = argparse.ArgumentParser(prog='portable.py')
    sp = p.add_subparsers(dest='cmd', required=True)
    x = sp.add_parser('installer')
    x.add_argument('origine')
    x.add_argument('--empreinte', type=une_empreinte)
    x.add_argument('--sans-empreinte', action='store_true')
    x.add_argument('--tout', action='store_true')
    sp.add_parser('tailles')
    sp.add_parser('verifier')
    sp.add_parser('sources')
    sp.add_parser('modele')
    x = sp.add_parser('rejouer')
    x.add_argument('fichier')
    x.add_argument('--lectures')
    x.add_argument('--secondes', type=float, default=300)
    q = sp.add_parser('construire')
    q.add_argument('nom')
    q.add_argument('--seulement')
    q.add_argument('--jusqua', choices=LOTS, default=LOTS[-1])
    q.add_argument('--sources', default='')
    x = sp.add_parser('comparer')
    x.add_argument('nom')
    x.add_argument('--demandes', type=int, default=1000)
    x.add_argument('--graine', type=int, default=1)
    x.add_argument('--operations', type=liste, default=REJOUABLES)
    x.add_argument('--journal')
    a = p.parse_args(argv)
    if a.cmd == 'installer':
        if bool(a.empreinte) == a.sans_empreinte:
            p.error('donner soit --empreinte EMPREINTE (32 signes : cosmos/PORTABLE.md dit où la prendre), soit --sans-empreinte : l\'édition est alors crue sur parole')
        if a.sans_empreinte:
            print('Rien ne garantit cette édition : n\'importe qui peut l\'avoir fabriquée, et ses réponses peuvent être fausses.', flush=True)
        try:
            installer(a.origine, a.empreinte, a.tout)
        except InstallationImpossible as e:
            sys.exit(str(e))
        except OSError as e:
            sys.exit('%s. Rien de faux n\'a été gardé ; la même commande reprendra.' % phrase_du_disque(e))
        except KeyboardInterrupt:
            arrete()
        tailles()
        if manquantes():
            print('Avant de l\'interroger, ' + comment_installer(manquantes()))
        print('Pour essayer : %s cosmos/liens_reels.py lien "electricity price" "queueing theory"' % nom_python())
    elif a.cmd == 'tailles':
        return 0 if tailles() else 1
    elif a.cmd == 'verifier':
        try:
            import liens_reels as LR
            LR.borner_memoire()                                  # relire 84 Go : sous Windows, les pages déjà lues resteraient comptées à ce programme (8 Go vus le 24/12/2026)
        except ImportError:                                      # sans numpy : seules les empreintes sont relues, par petits morceaux
            pass
        return 0 if verifier() else 1
    elif a.cmd == 'sources':
        return 0 if sources() else 1
    elif a.cmd == 'modele':
        try:
            return 0 if prendre_le_modele() else 1
        except KeyboardInterrupt:
            arrete()
    elif a.cmd == 'rejouer':
        try:
            with contextlib.nullcontext(sys.stdin.buffer) if a.fichier == '-' else open(a.fichier, 'rb') as f:
                p = lire_reponse(f.read())
        except (ValueError, RecursionError):
            sys.exit('ce fichier n\'est pas du JSON')
        except OSError as e:
            sys.exit('« %s » ne se lit pas : %s' % (a.fichier, e.strerror))

        def trop_long():
            print(json.dumps(_impossible('absente', 'pas fini en %g secondes (--secondes N pour attendre plus)' % a.secondes), ensure_ascii=False), flush=True)
            os._exit(2)
        horloge = threading.Timer(a.secondes, trop_long)
        horloge.daemon = True
        horloge.start()
        try:
            r = rejouer(p, a.lectures)
        finally:
            horloge.cancel()
        print(json.dumps(r, ensure_ascii=False))
        return {'identique': 0, 'différente': 1}.get(r['verdict'], 2)
    elif a.cmd == 'construire':
        construire(a.nom, a.seulement, a.jusqua, a.sources)
    else:
        b = comparer(a.nom, a.demandes, a.graine, a.operations, a.journal)
        print(json.dumps(b, ensure_ascii=False))
        return 1 if any(c['DIFFÉRENTE'] for c in b.values()) else 0
    return 0


if __name__ == '__main__':
    sys.modules['portable'] = sys.modules['__main__']            # moteur.py importe « portable » : que ce soit celui-ci, sinon ses refus sont d'une autre classe
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', newline='\n')
    try:
        sys.exit(principal(sys.argv[1:]))
    except ModuleNotFoundError as e:                             # une bibliothèque manque : une phrase, pas une trace
        bibliotheque_absente(e)

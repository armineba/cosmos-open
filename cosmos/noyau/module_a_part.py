# -*- coding: utf-8 -*-
"""Les réglages de wasmtime (moteur), et la compilation d'un module étranger dans un processus à part (ouvrier.py), borné en
mémoire et en temps de processeur. wasmtime n'a aucune borne à lui, et aucun tri d'avance ne voit tout : une fonction de 27 Ko bien
choisie prenait 16 s et 1,2 Go.

Une demande = les cinq réglages du moteur (un octet chacun) puis le module ; une réponse = le module compilé
(Module.serialize), que hote.py relit avec un moteur réglé pareil. Ces octets-là viennent de notre ouvrier, jamais du module.
Environ 0,2 s à lancer, puis quelques ms par module, 14 Mo au repos. Ce fichier ne charge que wasmtime : numpy réserve
450 Mo à lui seul."""
import os
import sys
import threading

ICI = os.path.dirname(os.path.abspath(__file__))
if ICI not in sys.path:
    sys.path.insert(0, ICI)

try:
    import wasmtime
    from wasmtime import _bindings
except (ImportError, OSError, RuntimeError):                      # pas installé, ou abîmé : rust_noyau le dit d'une ligne ; les autres importent wasmtime eux-mêmes
    wasmtime = None

import ouvrier

PILE_WASM = 48 << 20                  # programmes récursifs : la pile du module
PILE_FIL = 64 << 20                   # la pile du fil qui les exécute, au-dessus de PILE_WASM
CALCUL = 10                           # secondes de processeur laissées à wasmtime pour un module ; un module honnête de 459 Ko en prend 1
HORLOGE = 300                         # secondes d'horloge : seulement si la machine n'avance plus
ATTENTE = 120                         # secondes d'attente derrière d'autres modules étrangers
MEMOIRE = 512 << 20                   # octets que l'ouvrier peut engager, Python compris
FILS = 4                              # fils de wasmtime dans l'ouvrier, hors Windows : un par cœur, il prenait plus de mémoire sur une grosse machine, et y refusait un module qui passe ailleurs

_MOTEURS = {}
_PILE = threading.Lock()


def moteur(carburant=False, nan_stricts=False, horloge=False, profond=False, seul_fil=False):
    """carburant=True : compteur de wasmtime en plus (comparaison seulement). nan_stricts=True : NaN canoniques à
    chaque opération, utile seulement pour un module dont on n'a pas la source. horloge : arrêt possible à une durée.
    profond : grande pile, pour les programmes récursifs. seul_fil : compile une fonction à la fois."""
    budget = (carburant, nan_stricts, horloge, profond, seul_fil)
    if budget not in _MOTEURS:
        cfg = wasmtime.Config()
        cfg.consume_fuel = carburant
        cfg.cranelift_nan_canonicalization = nan_stricts
        cfg.wasm_relaxed_simd = False
        cfg.wasm_threads = False
        cfg.shared_memory = False
        # rien de ce que notre compilateur n'écrit pas : chaque extension serait une voie de plus hors du budget. (Couper
        # aussi « reference_types » rend un moteur nul dans wasmtime 51 ; les tables sont refusées par trier_sections.)
        cfg.wasm_multi_memory = False
        cfg.wasm_memory64 = False
        cfg.wasm_custom_page_sizes = False
        cfg.wasm_tail_call = False
        cfg.wasm_exceptions = False
        cfg.wasm_stack_switching = False
        cfg.wasm_gc = False
        cfg.wasm_function_references = False
        cfg.gc_support = False
        cfg.wasm_component_model = False
        cfg.wasm_simd = True
        cfg.wasm_bulk_memory = True
        cfg.wasm_multi_value = True
        cfg.cranelift_opt_level = 'speed'
        cfg.parallel_compilation = not seul_fil
        cfg.epoch_interruption = horloge
        if profond:
            # wasmtime refuse une pile plus grande que celle des appels « async » (inutilisés ici) : on lève les deux
            _bindings.wasmtime_config_async_stack_size_set(cfg.ptr(), PILE_WASM + (1 << 20))
            cfg.max_wasm_stack = PILE_WASM
        _MOTEURS[budget] = wasmtime.Engine(cfg)
    return _MOTEURS[budget]


def sur_grande_pile(f):
    """f() sur un fil à pile de PILE_FIL octets : wasmtime y a la place promise à un programme récursif."""
    sortie = []

    def tourner():
        try:
            sortie.append((f(), None))
        except BaseException as e:                                # rendue telle quelle à l'appelant
            sortie.append((None, e))
    with _PILE:                                                   # réglage commun à tout le processus
        ancienne = threading.stack_size(PILE_FIL)
        try:
            fil = threading.Thread(target=tourner)
            fil.start()
        finally:
            threading.stack_size(ancienne)
    fil.join()
    if sortie[0][1] is not None:
        raise sortie[0][1]
    return sortie[0][0]


OUVRIER = ouvrier.Ouvrier(__file__, CALCUL, HORLOGE, ATTENTE)


def travailler(demande):
    return wasmtime.Module(moteur(*(bool(x) for x in demande[:5])), demande[5:]).serialize()


if __name__ == '__main__':
    if os.name != 'nt':
        os.environ['RAYON_NUM_THREADS'] = str(FILS)               # lu par wasmtime à son premier module
    ouvrier.servir(travailler, MEMOIRE, HORLOGE)

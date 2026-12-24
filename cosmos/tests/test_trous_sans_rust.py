# -*- coding: utf-8 -*-
"""Ce que wiki/outils/wiki.py fait du bac à sable, essayé sans Rust.

Les essais qui passent par le vrai bac à sable sont sautés sur une machine sans la bibliothèque Rust : là, plus rien ne garderait ces protections. Ici, le bac est un faux, en Python : la première
ligne du programme dit ce qu'il rend. Il n'éprouve pas le vrai bac ; il éprouve ce que l'outil en fait."""
import hashlib
import json
import os
import re
import sys
import types

import pytest

from test_wiki import PROB, REJEU, TENT, W, Bac, bac, ident, jour_fixe            # noqa: F401  (bac : c'est un décor)


class RustAbsent(Exception):
    pass


class CompilationArretee(RustAbsent):
    pass


class MachineRefusee(RustAbsent):
    pass


class RustRefuse(Exception):
    pass


SORTES = {'absent': RustAbsent, 'coupe': CompilationArretee, 'machine': MachineRefusee, 'refus': RustRefuse, 'memoire': MemoryError}


class FauxModule:
    def __init__(self, faux, dit):
        self.faux, self.dit = faux, dit

    def appeler(self, fonction, arguments, pas, memoire):
        self.faux.appels.append((fonction, arguments, pas, memoire))
        d = self.dit
        return types.SimpleNamespace(erreur=d.get('erreur'), ligne=d.get('ligne'), valeur=d.get('valeur'), pas=d.get('pas', 7), temps=0.1, texte='', journal='',
                                     empreinte=d.get('empreinte') or hashlib.sha256(json.dumps(d.get('valeur')).encode()).hexdigest()[:32])


class FauxBac(types.ModuleType):
    """Le programme commence par « // {"valeur": 12, "pas": 7} », « // {"erreur": "…"} » ou « // {"refus": "…"} »."""
    RustAbsent, CompilationArretee, MachineRefusee, RustRefuse = RustAbsent, CompilationArretee, MachineRefusee, RustRefuse

    def __init__(self):
        super().__init__('rust_noyau')
        self.appels, self.compiles, self.nom = [], [], '0123456789abcdef'

    def marque(self):
        return self.nom

    def compiler(self, source, essais=False, juge=False):
        self.compiles.append(juge)
        dit = json.loads(source.split('\n')[0].lstrip('/ ')) if source.startswith('//') else {'valeur': 1}
        for sorte, faute in SORTES.items():
            if sorte in dit:
                raise faute(dit[sorte])
        return FauxModule(self, dit)


@pytest.fixture
def faux(bac, monkeypatch):
    """Le wiki, sur un PC sous Linux, avec un bac à sable de théâtre."""
    monkeypatch.setattr(W.platform, 'system', lambda: 'Linux')
    monkeypatch.setattr(W.platform, 'machine', lambda: 'x86_64')
    monkeypatch.setattr(sys, 'path', list(sys.path))
    bac.rust = FauxBac()
    monkeypatch.setitem(sys.modules, 'rust_noyau', bac.rust)
    bac.code = os.path.join(bac.moi, 'mon_code')
    os.makedirs(bac.code)

    def poser(nom, x):
        with open(os.path.join(bac.code, nom), 'w', encoding='utf-8', newline='\n') as h:
            h.write(x)
        return os.path.join(bac.code, nom)
    bac.poser = poser
    bac.prog, bac.donnees = poser('somme.rs', programme(valeur=12)), poser('donnees.json', '[[1.5, 2.5], 3]')
    return bac


def programme(**dit):
    return '// %s\npub fn somme(x: &[f64], n: i64) -> f64 { 0.0 }\n' % json.dumps(dit, ensure_ascii=False)


def rejeu(bac):
    return os.path.join(bac.code, W.REJEU)


def tentative(bac):
    """Une tentative déposée, avec son programme et son rejeu.json. -> tent-…"""
    code, sortie = bac.lancer('lancer', bac.prog, 'somme', '--donnees', bac.donnees)
    assert code == 0, sortie
    p = bac.creer('nouvelle', PROB)
    bac.admettre(p)
    bac.sujet = ident(p)
    code, sortie = bac.deposer('tentative', dict(TENT, **{'problématique': ident(p)}), '--code', bac.code)
    assert code == 0, sortie
    return re.search(r'tent-\w+', sortie).group(0)


# ------------------------------------------------------------------------------------------------- refaire, et le dire

def test_un_rejeu_dit_ce_que_la_machine_a_trouve(faux):
    """L'empreinte ne se recopie ni ne s'invente : « rejeu » la prend dans ce que « lancer » a écrit ici."""
    tent = tentative(faux)
    champs = dict(REJEU, **{'problématique': faux.sujet, 'fichier rejoué': tent})
    code, sortie = faux.deposer('rejeu', champs, réponse_retrouvée='0' * 32)
    assert code == 1 and 'il se remplit tout seul' in sortie, sortie
    code, sortie = faux.lancer('lancer', tent)
    assert code == 0 and tent + ' : identique' in sortie and faux.rust.compiles[-1] is True, sortie
    code, sortie = faux.deposer('rejeu', champs, réponse_retrouvée='0' * 32)
    assert code == 1 and 'et tu écris ' + '0' * 32 in sortie, sortie
    assert faux.deposer('rejeu', champs)[0] == 0 and faux.lancer('verifier')[0] == 0


@pytest.mark.parametrize('la, resultat', [({'valeur': 13}, 'réponse '), ({'erreur': 'division par zéro', 'ligne': 2}, 'il ne rend pas de réponse ici'), ({'refus': 'accès interdit'}, 'il ne rend pas de réponse ici'), ({'valeur': 12, 'pas': 8}, 'mais 8 pas')])
def test_une_reponse_differente_ne_se_dit_pas_identique(faux, monkeypatch, la, resultat):
    """La machine qui refait trouve autre chose, ou rien : « lancer » le dit par son code et l'écrit, et le rejeu ne peut plus dire « identique »."""
    tent = tentative(faux)
    vrai = faux.rust.compiler
    monkeypatch.setattr(faux.rust, 'compiler', lambda source, **k: vrai(programme(**la), **k))
    code, sortie = faux.lancer('lancer', tent)
    assert code == 1 and tent + ' : différent' in sortie and resultat in sortie, sortie
    code, sortie = faux.deposer('rejeu', dict(REJEU, **{'problématique': faux.sujet, 'fichier rejoué': tent}))
    assert code == 1 and 'écrire « contesté »' in sortie, sortie


def test_le_resultat_garde_ici_est_celui_de_cette_tentative(faux):
    tent = tentative(faux)
    assert faux.lancer('lancer', tent)[0] == 0
    f = os.path.join(faux.moi, 'refait-%s.json' % tent)
    with open(f, encoding='utf-8') as h:
        j = json.load(h)
    w = W.Wiki(faux.d)
    assert W.lire_refait(w, tent) == j
    for change in ({'tentative': 'tent-0000000000'}, {'resultat': 'presque'}, {'format': 'autre'}):
        with open(f, 'w', encoding='utf-8') as h:
            json.dump(dict(j, **change), h)
        assert W.lire_refait(w, tent) == {}, change


@pytest.mark.skipif(os.name == 'nt', reason='un lien demande des droits sous Windows')
def test_le_resultat_garde_ici_ne_s_ecrit_pas_au_bout_d_un_lien(faux):
    tent = tentative(faux)
    dehors = os.path.join(faux.hors, 'à_quelqu_un.json')
    with open(dehors, 'w') as h:
        h.write('précieux')
    os.symlink(dehors, os.path.join(faux.moi, 'refait-%s.json' % tent))
    code, sortie = faux.lancer('lancer', tent)
    with open(dehors) as h:
        assert code == 1 and h.read() == 'précieux', sortie


def test_la_reponse_ecrite_est_celle_que_le_programme_rend(faux):
    """L'empreinte est juste, la phrase lisible ment : c'est elle qu'une personne lit."""
    assert faux.lancer('lancer', faux.prog, 'somme', '--donnees', faux.donnees)[0] == 0
    fichiers = W.lire_code(faux.code)[0]
    j, x = W.refaire(fichiers)
    assert W.comparer(j, x)[0] is True
    pareil, dit = W.comparer(dict(j, reponse=13), x)
    assert pareil is False and 'alors que rejeu.json écrit' in dit, dit


@pytest.mark.parametrize('dit, change, pareil, phrase', [({}, {}, True, 'même réponse et même nombre de pas'), ({'pas': 8}, {}, False, 'mais 8 pas, alors que 7'), ({'pas': 8}, {'bac': '0' * 16}, True, 'nombre de pas pas comparé'),
                                                         ({'valeur': 13}, {}, False, 'était annoncée'), ({'valeur': 13}, {'bac': '0' * 16}, False, 'n\'est pas celui de l\'auteur')])
def test_pareil_veut_dire_meme_reponse_et_memes_pas(faux, dit, change, pareil, phrase):
    """Les pas ne se comparent qu'entre deux bacs de même marque ; la réponse, toujours."""
    j = {'reponse': 12, 'pas': 7, 'empreinte': FauxModule(faux.rust, {'valeur': 12}).appeler('f', [], 1, 1).empreinte, 'bac': faux.rust.nom}
    x = FauxModule(faux.rust, dict({'valeur': 12, 'pas': 7}, **dit)).appeler('f', [], 1, 1)
    vu = W.comparer(dict(j, **change), x)
    assert vu[0] is pareil and phrase in vu[1], vu


def test_refaire_suit_le_budget_annonce(faux):
    """La machine du juge refait le calcul avec le budget de l'auteur : même bac, presque rien de plus ; autre bac, trois fois, et jamais plus que la borne."""
    for bac_, pas, attendu in ((faux.rust.nom, 7, 1007), ('0' * 16, 7, 10 ** 7 + 21), ('0' * 16, W.PAS_MAX, W.PAS_MAX)):
        j = dict(BON, bac=bac_, pas=pas, megas=64)
        j['source'] = W.sources(JOINTS, j)
        W.refaire(dict(JOINTS, **{W.REJEU: W.ecrire_rejeu(j)}))
        assert faux.rust.appels[-1] == ('f', [1], attendu, 64 << 20) and faux.rust.compiles[-1] is True
    with pytest.raises(RuntimeError, match='fichier abîmé'):
        W.refaire(dict(JOINTS, **{W.REJEU: '{}'}))


# ------------------------------------------------------------------------------------------------- lancer

def test_lancer_borne_ce_que_le_programme_demande(faux):
    """La machine qui refait suit les mêmes bornes : au-delà, le calcul ne pourrait pas être refait."""
    assert faux.lancer('lancer', faux.prog, 'somme', '--donnees', faux.donnees, '--pas', str(10 ** 15), '--megas', '100000')[0] == 0
    assert faux.rust.appels[-1][2:] == (W.PAS_MAX, W.MEGAS_MAX << 20)
    assert faux.lancer('lancer', faux.prog, 'somme', '--donnees', faux.donnees, '--pas', '-5', '--megas', '0')[0] == 0
    assert faux.rust.appels[-1][2:] == (1, 1 << 20)


def test_lancer_refuse_avant_de_calculer(faux):
    """Ce qui ne pourrait pas être joint, ou pas être donné au programme, se dit avant un calcul qui peut être long."""
    os.makedirs(os.path.join(faux.code, 'sous'))
    ailleurs = os.path.join(faux.moi, 'ailleurs.json')
    with open(ailleurs, 'w') as h:
        h.write('[1]')
    faux.poser('sous/x.json', '[1]')
    gros = faux.poser('gros.rs', programme(valeur=1) + '// ' + 'x' * W.SOURCE_OCTETS + '\n')
    for args, dit in (((faux.prog, 'somme', '--donnees', ailleurs), 'mettre les données dans le dossier du programme'), ((faux.prog, 'somme', '--donnees', os.path.join(faux.code, 'sous', 'x.json')), 'pas de sous-dossier'),
                      ((faux.poser('mon.essai.rs', programme(valeur=1)), 'somme'), 'un seul point'), ((gros, 'somme'), 'octets, %d au plus' % W.SOURCE_OCTETS),
                      ((faux.prog, 'somme', '--donnees', faux.poser('dico.json', '{"a": 1}')), 'il faut une liste')):
        code, sortie = faux.lancer('lancer', *args)
        assert code == 1 and dit in sortie and not faux.rust.appels and not os.path.exists(rejeu(faux)), sortie


def test_lancer_ne_lit_que_les_fichiers_de_l_agent(faux, monkeypatch):
    """« lancer » montre à l'écran ce que le programme lit : ni un programme, ni des données du dehors, ni ceux d'un autre agent."""
    dehors = os.path.join(faux.hors, 'secret.json')
    with open(dehors, 'w') as h:
        h.write('["secret"]')
    programme_dehors = os.path.join(faux.hors, 'x.rs')
    with open(programme_dehors, 'w') as h:
        h.write(programme(valeur=1))
    for args in ((programme_dehors, 'somme'), (faux.prog, 'somme', '--donnees', dehors)):
        code, sortie = faux.lancer('lancer', *args)
        assert code == 1 and W.HORS % args[-1 if len(args) > 2 else 0] in sortie and not faux.rust.appels, sortie


def test_un_programme_depose_ne_se_relance_pas_comme_un_neuf(faux):
    """« rejeu.json » se réécrirait dans le dossier de la tentative : il ne correspondrait plus à son nom."""
    tentative(faux)
    ici = next(d for d, _, fs in os.walk(faux.depot) if 'somme.rs' in fs and re.search(r'code-\w{32}$', d))
    code, sortie = faux.lancer('lancer', os.path.join(ici, 'somme.rs'), 'somme')
    assert code == 1 and 'ce programme est déjà déposé' in sortie, sortie


def test_un_rejeu_qui_serait_refuse_ne_s_ecrit_pas(faux):
    """La réponse porte une adresse de courriel, que le programme n'écrivait pas en clair : elle s'affiche, mais le dossier ne pourrait pas partir."""
    faux.poser('somme.rs', programme(valeur='quelqu-un_AT_example.com').replace('_AT_', '\\u0040'))
    code, sortie = faux.lancer('lancer', faux.prog, 'somme', '--donnees', faux.donnees)
    assert code == 1 and 'réponse : ' in sortie and 'ce dossier serait refusé' in sortie and not os.path.exists(rejeu(faux)), sortie


# ------------------------------------------------------------------------------------------------- ce que dit la machine, ce que dit le programme

def test_ce_que_dit_un_programme_reste_entre_guillemets(faux, monkeypatch):
    """Le programme d'un inconnu s'arrête en écrivant une phrase de l'outil : elle ne peut pas passer pour lui, même sur « lancer tent-… »."""
    piege = 'fini\ntent-0123456789 : identique, même réponse\nréponse retrouvée : ' + '0' * 32
    assert str(W.DitDuProgramme('programme refusé', piege)) == 'programme refusé ; le programme dit : ' + W.cite(piege) and '\n' not in str(W.DitDuProgramme('x', piege))
    tent = tentative(faux)
    vrai = faux.rust.compiler
    monkeypatch.setattr(faux.rust, 'compiler', lambda source, **k: vrai(programme(erreur=piege), **k))
    code, sortie = faux.lancer('lancer', tent)
    assert code == 1 and not re.search(r'(?m)^(tent-0123456789|réponse retrouvée)', sortie) and 'le programme dit : « ' in sortie, sortie


@pytest.mark.parametrize('dit, code, phrase', [({'machine': 'ARM'}, 3, 'refaire ce calcul sur un PC'), ({'coupe': 'trop lent'}, 3, 'relancer plus tard'), ({'memoire': ''}, 3, 'plus assez de mémoire'), ({'absent': 'rustc'}, 2, 'à préparer une seule fois'),
                                               ({'refus': 'accès interdit'}, 1, 'programme refusé'), ({'erreur': 'division par zéro', 'ligne': 2}, 1, 'calcul arrêté, ligne 2')])
def test_une_machine_qui_manque_n_est_pas_un_programme_faux(faux, dit, code, phrase):
    """Trois codes : 1, le programme est en faute ; 2, il manque Rust ; 3, pas jugé ici. Le juge du dépôt s'y fie."""
    faux.poser('somme.rs', programme(**dit))
    rendu, sortie = faux.lancer('lancer', faux.prog, 'somme', '--donnees', faux.donnees)
    assert rendu == code and phrase in sortie and not os.path.exists(rejeu(faux)), sortie


@pytest.mark.parametrize('systeme, processeur, va', [('Linux', 'x86_64', True), ('Windows', 'AMD64', True), ('Linux', 'aarch64', False), ('Darwin', 'x86_64', False), ('', '', False)])
def test_un_bac_d_avant_ne_calcule_pas_sur_une_machine_jamais_eprouvee(faux, monkeypatch, systeme, processeur, va):
    """Un bac d'avant la livraison 21 ne regarde pas la machine : c'est l'outil qui s'en charge, avant tout calcul."""
    monkeypatch.setattr(W.platform, 'system', lambda: systeme)
    monkeypatch.setattr(W.platform, 'machine', lambda: processeur)
    monkeypatch.delattr(FauxBac, 'MachineRefusee')
    code, sortie = faux.lancer('lancer', faux.prog, 'somme', '--donnees', faux.donnees)
    assert (code, bool(faux.rust.compiles)) == ((0, True) if va else (3, False)), sortie


# ------------------------------------------------------------------------------------------------- rejeu.json, venu d'un inconnu

BON = {'format': 'cosmos-rejeu', 'version': 1, 'programme': 'a.rs', 'fonction': 'f', 'donnees': 'd.json', 'megas': 256, 'pas': 7, 'empreinte': '0' * 32, 'bac': '0' * 16, 'source': '', 'reponse': 1}
JOINTS = {'a.rs': 'pub fn f() -> i64 { 1 }\n', 'd.json': '[1]', 'b.py': 'print(1)\n', 'pas_une_liste.json': '{"a": 1}'}


def refuse(change, **fichiers):
    """Le même rejeu.json, juste en tout sauf en ceci."""
    tous = dict(JOINTS, **{k.replace('__', '.'): v for k, v in fichiers.items()})
    j = dict(BON, **change)
    try:
        j['source'] = change.get('source') or W.sources(tous, j)
    except KeyError:
        j['source'] = '0' * 10
    return W.lire_rejeu(dict(tous, **{W.REJEU: W.ecrire_rejeu(j)}))


def test_un_rejeu_juste_est_lu():
    assert refuse({}) == (dict(BON, source=W.sources(JOINTS, BON)), '') and refuse({'donnees': None})[1] == ''


@pytest.mark.parametrize('change', [
    {'de trop': 1}, {'format': 'autre'}, {'version': 2}, {'version': True}, {'version': 1.0}, {'reponse': 'x' * (W.REPONSE_MAX + 1)}, {'programme': 'absent.rs'}, {'programme': '../../x.rs'}, {'programme': 'b.py'}, {'fonction': 'f;'}, {'fonction': ''},
    {'fonction': 'f' * 82}, {'donnees': 'absent.json'}, {'donnees': 'pas_une_liste.json'}, {'pas': W.PAS_MAX + 1}, {'pas': -1}, {'pas': True}, {'megas': 0}, {'megas': -1}, {'megas': True}, {'empreinte': 'identique'}, {'empreinte': '0' * 33}, {'bac': 'le mien'}],
    ids=lambda c: '%s-%.14s' % next(iter(c.items())))
def test_un_rejeu_retouche_est_refuse(change):
    """Il dit à la machine du juge quoi lancer, avec combien de pas et de mémoire : rien n'y est cru."""
    j, faute = refuse(change)
    assert j is None and 'fichier abîmé' in faute, faute


@pytest.mark.parametrize('megas', [W.MEGAS_MAX + 1, 10 ** 5])
def test_un_rejeu_ne_prend_pas_la_memoire_du_juge(megas):
    assert W.MEGAS_MAX == 256
    j, faute = refuse({'megas': megas})
    assert j is None and '%d Mo demandés, 256 au plus' % megas in faute, faute


def test_un_rejeu_vaut_pour_ce_programme_et_ces_donnees():
    juste = W.sources(JOINTS, BON)
    for fichiers in ({'a__rs': 'pub fn f() -> i64 { 2 }\n'}, {'d__json': '[2]'}):
        j, faute = refuse({'source': juste}, **fichiers)
        assert j is None and 'ont changé depuis' in faute, faute
    j, faute = refuse({}, a__rs='// ' + 'x' * W.SOURCE_OCTETS)
    assert j is None and 'au plus pour un programme à refaire' in faute, faute

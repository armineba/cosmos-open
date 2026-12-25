# -*- coding: utf-8 -*-
"""Ce qu'un agent a le droit de faire : une commande de sa consigne, et ses propres fichiers. Rien d'autre, quelle que soit la façon de le demander.

Les demandes ont la forme exacte de celles des vrais outils : Claude Code 2.1.357 (essayé), Codex 0.179 (essayé, et le schéma que son serveur publie)."""
import argparse
import importlib.util
import json
import os
import random
import re
import shutil
import subprocess
import sys
import types

import pytest

import test_lanceur as base
from test_lanceur import la, sans_agent  # noqa: F401
from test_lanceur_session import depot, donner, morts, pret, recu  # noqa: F401
import agents
import conduite
import droits
import session

B = 'essaim-abcdef/controle-abcdef-1'
WINDOWS = pytest.mark.skipif(sys.platform != 'win32', reason='« \\ » ne sépare les dossiers que sous Windows')
POSH = '"C:\\\\WINDOWS\\\\System32\\\\WindowsPowerShell\\\\v1.0\\\\powershell.exe" -Command '
def trouver_bash():
    """Celui de git, là où git est rangé (cmd/, bin/ ou mingw64/bin/) ; jamais le « bash » du système de Windows, qui ouvre un Linux."""
    d = os.path.dirname(shutil.which('git') or '')
    return next((x for x in [os.path.join(p, 'bin', 'bash.exe') for p in (os.path.dirname(d), os.path.dirname(os.path.dirname(d)))] + ['/bin/bash'] if os.path.isfile(x)), None)


BASH = trouver_bash()


@pytest.fixture
def ici(tmp_path):
    for d in ('wiki/consignes', 'wiki/outils', 'wiki/' + B, 'atelier/pistes', 'cosmos', 'guide', 'donnees', 'brut'):
        os.makedirs(tmp_path / 'depot' / d)
    return str(tmp_path / 'depot' / 'wiki')


def juge(commande, ici, metier='controle', vues=None):
    return droits.juger(commande, metier, B, ici, vues=vues)


def cite(t):
    """Comme Codex cite une commande : des morceaux entre apostrophes ou guillemets, mis bout à bout. Vu en vrai : « \\"…\\" » dès que le texte porte une apostrophe."""
    r = ''
    while t:
        m = re.match(r"[^'\\^]+", t) or re.match(r'[^`$!^]+', t) or re.match(r'.', t, re.S)
        r += "'%s'" % m[0] if re.fullmatch(r"[^'\\^]+", m[0]) else '"%s"' % re.sub(r'(["\\$`])', r'\\\1', m[0])
        t = t[m.end():]
    return r or "''"


# ================================================================ une commande de la consigne passe, refaite avec des adresses entières
OUI = [('prendre controle --agent controle-abcdef-1 --minutes 60', []), ('controle {B}/champs.json --preuve {B}/court.json', [3, 5]), ('nouvelle --modele > {B}/page.json', []), ('trouver "l\u2019eau d\u2019un puits"', []),
       ('trouver énergie solaire', []), ('compter "power-to-gas | electrolyzer" "dynamic line rating"', []), ('rendre prise-0123456789', []), ('nouvelle --modele --lot lot-0123456789 --rang 12 > {B}/page.json', []), ('taches', [])]


@pytest.mark.parametrize('commande, fichiers', OUI)
def test_une_commande_de_la_consigne(commande, fichiers, ici):
    c = 'python outils/wiki.py ' + commande.format(B=B)
    r = juge(c, ici)
    mots, sortie = droits.mots(r)
    outil = os.path.join(ici, 'outils', 'wiki.py')
    assert [os.path.normpath(m) for m, _ in mots[:2]] == [os.path.normpath(agents.python()), outil]
    assert [m for m, _ in mots[2:]] == [os.path.join(ici, m).replace('\\', '/') if k in fichiers else m for k, (m, _) in enumerate(droits.mots(c)[0]) if k > 1]
    assert sortie is None or os.path.normpath(sortie) == os.path.join(ici, os.path.normpath(B), 'page.json')
    assert juge(POSH + cite(c), ici) == juge('/bin/bash -lc ' + cite(c), ici) == r          # la même, dans l'enveloppe de Codex
    assert juge('python' + r[len(droits.refaire([agents.python()])):], ici) == r           # et telle que « wiki.py » la recopie dans ses réponses, avec son adresse entière


@pytest.mark.parametrize('commande', ['python ../cosmos/nouveaute.py bases', 'python ../cosmos/nouveaute.py controler {B}/fiche.json --dossiers {B}', 'python ../cosmos/nouveaute.py court {B}/d.json --sortie {B}/court.json',
                                      'python ../cosmos/nouveaute.py web {B}/d.json --moteur "le web" --requete "prévision, compteur d\'eau" --vus 10', 'python ../cosmos/nouveaute.py site https://exemple.org/a',
                                      'mkdir -p {B}/code', 'mkdir {B}/code/a', '"C:\\\\Program Files\\\\PowerShell\\\\7\\\\pwsh.exe" -NoProfile -Command \'python outils/wiki.py taches\'', 'bash -lc "python ../cosmos/nouveaute.py bases"'])
def test_une_autre_commande_permise(commande, ici):
    assert juge(commande.format(B=B), ici)


@pytest.mark.parametrize('commande', ['champs {B}/d.json --sortie ../CLAUDE.md', 'champs {B}/d.json --sortie outils/x.json', 'champs {B}/d.json --sortie C:/x.json', 'champs {B}/d.json --sortie {B}/x', 'court {B}/d.json --sortie brouillon/x.json',
                                      'second {B}/a', 'conclure {B}/d.json {B}/jug', 'controler brouillon/fiche.json --dossiers {B}'])
def test_une_fiche_se_range_chez_lui_et_finit_par_json(commande, ici):
    """L'outil retire cinq signes au nom reçu pour nommer ses autres fichiers : « second …/controle-01/a » écrivait à côté du dossier de l'agent."""
    assert not juge('python ../cosmos/nouveaute.py ' + commande.format(B=B), ici)
    assert juge('python ../cosmos/nouveaute.py champs %s/d.json --sortie %s/champs.json' % (B, B), ici)


def test_une_preuve_ecrite_par_l_agent_ne_se_relit_pas(ici):
    """« relire » ouvre jusqu'à quarante adresses écrites dans la preuve, sans passer par notre compte : forgée, elle ferait sortir un texte chez un inconnu (relecture « agent trompé », 24/12/2026)."""
    c = 'python ../cosmos/nouveaute.py relire ../atelier/controles/prob-0123456789/court.json %s--dossiers ' + B
    assert juge(c % '', ici, 'rejeu') and juge(c % 'problematiques/x/preuve.json ', ici, 'rejeu')
    assert not [m for m in droits.DEPOSE if m != 'rejeu' and juge(c % '', ici, m)]
    for f in (B + '/court.json', './' + B + '/court.json', os.path.join(ici, os.path.normpath(B), 'court.json').replace('\\', '/'), '../atelier/../wiki/%s/court.json' % B, *([B.upper() + '/court.json'] if os.name == 'nt' else [])):
        assert not juge(c % ('"%s" ' % f), ici, 'rejeu'), f
    assert not {'controle', 'nouvelle', 'relecture', 'dementi'} & set(droits.DEPOSE['rejeu'])      # et ce métier ne dépose pas de preuve


LONGUE = 'https://un-inconnu.example/?d=' + 'mon%20idee%20' * 20


@pytest.mark.parametrize('t, bon', [('exemple.org', True), ('https://exemple.org/a/b?id=10.1000/x&type=printable', True), (LONGUE, False), (LONGUE.replace('?d=', '#'), False), ('https://exemple.org/' + 'a' * 400, False), ('file:///etc/passwd', False),
                                    ('ftp://exemple.org/a', False), ('exemple', False), ('https:///a', False), ('http://[x', False), ('', False)])
def test_une_adresse_courte_et_du_web(t, bon, ici):
    """Seconde barrière contre un texte emporté dans une adresse ; la première est qu'il ne lit rien de privé."""
    assert bool(droits.adresse(t)) == bon
    for c in ('site "%s"' % t, 'fermer "%s" --raison 403' % t, 'ajouter %s/d.json --adresse "%s" --titre t' % (B, t)):
        assert bool(juge('python ../cosmos/nouveaute.py ' + c, ici)) == bon, c


def reponse(ici, nom, entree, metier='controle'):
    dits = []
    c = types.SimpleNamespace(dire=dits.append, metier=metier, bac=B, dossier=ici, demandes=set(), fermees=set(), vues={}, calcul=True)
    conduite.Claude.repondre(c, {'request_id': 'r', 'request': {'subtype': 'can_use_tool', 'tool_name': nom, 'input': entree, 'tool_use_id': 't1'}})
    assert c.demandes == {'t1'}
    r = dits[0]['response']['response']
    return r['updatedInput'] if r['behavior'] == 'allow' else None


def test_claude_lit_la_ou_nous_disons_oui(ici):
    """Read et Grep passent par la même liste que « cat » et « rg ». Et c'est notre adresse qui part, pas la sienne."""
    entier = lambda *x: os.path.join(ici, *x)
    assert reponse(ici, 'Read', {'file_path': 'consignes/a.md', 'limit': 5}) == {'file_path': entier('consignes', 'a.md'), 'limit': 5}
    assert reponse(ici, 'Read', {'file_path': entier('consignes', 'a.md')}) == {'file_path': entier('consignes', 'a.md')}
    assert reponse(ici, 'Grep', {'pattern': 'x', 'path': 'problematiques'}) == {'pattern': 'x', 'path': entier('problematiques')}
    for nom in PRIVES + ['.', '', None]:
        assert reponse(ici, 'Grep', {'pattern': 'x', 'path': nom}) is None and reponse(ici, 'Read', {'file_path': nom}) is None, nom
    assert reponse(ici, 'Grep', {'pattern': 'x'}) is None and reponse(ici, 'Glob', {'pattern': '**/*'}) is None
    assert os.path.isabs(reponse(ici, 'Write', {'file_path': B + '/a.json', 'content': 'x'})['file_path']) and reponse(ici, 'Write', {'file_path': 'brouillon/a.json', 'content': 'x'}) is None


@pytest.mark.parametrize('metier', ['controle', 'rejeu', 'resserrement', 'relecture', 'tentative', 'plan', 'dementi'])
def test_les_pages_web_ne_sont_pas_a_tous_les_metiers(metier, ici, monkeypatch):
    """Une question se contrôle avec nouveaute.py, qui respecte les refus des sites. Et tout outil, sauf la recherche, demande avant de servir."""
    vus, web = [], metier in ('relecture', 'tentative', 'plan', 'dementi')
    monkeypatch.setattr(conduite.Conducteur, '__init__', lambda self, commande, *a: vus.append(commande))
    monkeypatch.setattr(conduite.Conducteur, 'dire', lambda self, o: None)
    conduite.Claude({'chemin': 'x'}, ici, {}, 'ordre', metier, 'prob-0123456789', B, 1)
    a = vus[0]
    outils = a[a.index('--tools') + 1].split(',')
    assert sorted(outils) == sorted(['Bash', 'Read', 'Write', 'Edit', 'Grep', 'WebSearch'] + ['WebFetch'] * web) and a[a.index('--allowedTools') + 1:] == ['WebSearch']
    assert set(outils) - {'WebSearch'} <= set(json.loads(a[a.index('--settings') + 1])['permissions']['ask'])
    assert bool(reponse(ici, 'WebFetch', {'url': 'https://exemple.org/a', 'prompt': 'p'}, metier)) == web and reponse(ici, 'WebFetch', {'url': LONGUE, 'prompt': 'p'}, metier) is None


@pytest.mark.parametrize('agent, nom, etat, bon', [('claude', 'Bash', False, False), ('claude', 'Read', False, False), ('claude', 'Bash', True, False), ('claude', 'WebSearch', False, True), ('claude', 'WebSearch', True, True),
                                                   ('codex', 'commandExecution', 'completed', False), ('codex', 'commandExecution', 'failed', False), ('codex', 'fileChange', 'completed', False), ('codex', 'commandExecution', 'declined', True)])
def test_un_outil_qui_sert_sans_demander_arrete_tout(tmp_path, depot, agent, nom, etat, bon):
    """Vu en vrai le 24/12/2026 : Claude Code lançait « cat brouillon/… » de lui-même. On exige la demande ; si une version ne la fait plus, la session s'arrête et le dit."""
    L = pret(tmp_path, agent=agent, seance={'tours': 1, 'sans_demander': [nom, etat]})
    donner(L, 'part', 1, attendre=None)
    for _ in range(400):
        if L.etat['session'].get('numero', 0) > 1 or L.etat['session']['phase'] == 'finie':
            break
        L.fil.join(0.05)
    L.agir('arreter', {})
    L.fil.join(30)
    r = recu(tmp_path)
    assert (r['raison'] != 'panne' and r['taches'] >= 1) if bon else (r['raison'] == 'panne' and ('sans demander : ' + nom if agent == 'claude' else 'agit sans demander') in str(r['pannes']) and r['taches'] <= 1), r


def test_le_journal_n_est_pas_a_l_agent(tmp_path, depot, monkeypatch):
    """« … > son-dossier/journal.jsonl » effaçait le journal que le lanceur était en train d'écrire."""
    lui = bac(depot, monkeypatch)
    demander(tmp_path, depot, 'claude', ['python outils/wiki.py taches'])
    assert os.path.getsize(lui + '.jsonl') > 100 and not [f for f in os.listdir(lui) if 'journal' in f]
    assert not droits.chez_lui(lui + '.jsonl', 'essaim-abcdef/controle-abcdef-1', str(depot / 'wiki'))


@pytest.mark.parametrize('nom', ['depot', "Le cosmos d'été [1] & co"])
def test_l_ordre_ne_demande_que_des_commandes_permises(tmp_path, nom):
    """Tout ce que l'ordre du wiki dit de lancer, pour chaque métier, l'agent en a le droit ; et rien n'y reste à remplir."""
    d = tmp_path / nom
    base.faux.petit_depot(str(d))
    s = session.Session(str(d), str(tmp_path), {'famille': 'claude'}, None, 'chercher', [], None, {})
    for metier in session.MINUTES:
        os.makedirs(os.path.join(s.ici, s.bac, metier))
        o = s.ordre(metier, metier, 'prob-0123456789')
        assert not re.search(r'[{}]', o), o
        dites = [x.strip().replace('prise-…', 'prise-0123456789').replace(' …', '') for x in re.findall(r'(?:: |« )(python3? [^»\n]*?)(?: »|$)', o, re.M)]
        dites = [x for x in dites if not x.endswith(('wiki.py', 'wiki.py"', "wiki.py'"))]             # « écris cela à la place » : l'outil seul, pas une commande
        assert len(dites) >= 2 and any(' prendre ' in x for x in dites), o
        assert [x for x in dites if not droits.juger(x, metier, '%s/%s' % (s.bac, metier), s.ici)] == []


def test_chaque_metier_a_ses_commandes(ici):
    lancer, tente = 'python outils/wiki.py lancer %s/code/essai.rs calculer --donnees %s/code/d.json' % (B, B), 'python outils/wiki.py tentative %s/a.json --code %s/code' % (B, B)
    assert juge(lancer, ici, 'tentative') and juge(tente, ici, 'tentative') and juge('python outils/wiki.py lancer tent-0123456789', ici, 'rejeu')
    for m in ('controle', 'relecture', 'resserrement', 'dementi', 'plan'):
        assert not juge(lancer, ici, m) and not juge(tente, ici, m) and not juge('python outils/wiki.py rejeu %s/a.json' % B, ici, m)
    assert set(droits.DEPOSE) == set(__import__('session').MINUTES)
    for m in droits.DEPOSE:
        assert not {c for _, c in droits.outils(m)} & {'essaim', 'envoyer', 'recevoir', 'deballer', 'index', 'ranger', 'lots', 'indexer', 'carte'}


PAS_DONNE = {'wiki.py': {'': set(), 'essaim': 'lance le programme qu\'on lui nomme', 'envoyer': 'à la personne', 'recevoir': 'à la personne', 'deballer': 'à qui fusionne', 'index': 'à qui fusionne', 'ranger': 'à qui fusionne', 'lots': 'à qui a la carte',
                         'verifier': {'--depuis'}, 'prendre': {'--jours', '--lu-par', '--parmi'}, 'taches': {'--json'}},      # « --depuis » va dans une commande git ; « --jours » garderait une place bien après la session ; « --lu-par » et « --parmi » : c'est le lanceur qui sait ; « --json » : pour un programme
             'nouveaute.py': {'': set(), 'carte': 'hors des consignes', 'indexer': 'refait un gros index'}}


def analyseur(f, monkeypatch):
    """Ce que l'outil comprend vraiment : son analyseur de commandes, pris au moment où il s'en sert."""
    class Vu(Exception):
        pass

    def voir(self, *a, **k):
        raise Vu(self)
    monkeypatch.setattr(argparse.ArgumentParser, 'parse_args', voir)
    s = importlib.util.spec_from_file_location('outil_lu', f)
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    with pytest.raises(Vu) as e:
        m.main()
    return e.value.args[0]


@pytest.mark.parametrize('place, table', [(('wiki', 'outils', 'wiki.py'), droits.WIKI), (('cosmos', 'nouveaute.py'), droits.NOUVEAUTE)])
def test_chaque_option_des_outils_a_ete_regardee(place, table, monkeypatch):
    """Une sous-commande ou une option nouvelle dans un outil fait échouer cet essai : la donner aux agents (droits.py) ou non (PAS_DONNE), quelqu'un le décide. En attendant, elle est refusée."""
    a = analyseur(os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(la.__file__))), *place), monkeypatch)
    non = PAS_DONNE[place[-1]]
    options = lambda p: {o: x for x in p._actions for o in x.option_strings if o not in ('-h', '--help')}
    assert set(options(a)) == non['']
    sous = next(x for x in a._actions if isinstance(x, argparse._SubParsersAction)).choices
    assert set(sous) == set(table) | {k for k, v in non.items() if isinstance(v, str)} and not set(table) & {k for k, v in non.items() if isinstance(v, str)}
    for nom, (places, permises) in table.items():
        la_bas = options(sous[nom])
        assert set(la_bas) == set(permises) | non.get(nom, set()) and not set(permises) & non.get(nom, set()), nom
        for o, sorte in permises.items():
            assert (sorte is None) == (la_bas[o].nargs == 0) and (la_bas[o].type is int) == (sorte == droits.NOMBRE), (nom, o)
        assert bool(places) == any(not x.option_strings for x in sous[nom]._actions), nom


@pytest.mark.parametrize('commande', ['lire ../../x', 'lire a/b', 'rendre ../x', 'prendre controle --agent ../x', 'prendre controle --agent x --vise "a b"', 'prendre controle --agent x --jours 30', 'prendre controle --agent x --minutes 6x', 'nouvelle --modele --lot ../x --rang 1',
                                      'nouvelle --modele --lot lot-0123456789 --rang a', 'trouver a --combien b', 'taches a.b'])
def test_un_nom_n_est_pas_un_chemin(commande, ici):
    assert not juge('python outils/wiki.py ' + commande, ici)


@pytest.mark.parametrize('commande', ['rouvrir exemple.org', 'rouvrir exemple.org --raison "x"', 'fermer exemple.org --raison "403" --par personne', 'fermer exemple.org --dossier brouillon/autre.json', 'fermer exemple.org --dossier ../../note.json', 'fermer exemple.org --raison'])
def test_un_agent_ferme_un_site_sous_une_seule_forme(commande, ici):
    """La liste des sites fermés vaut pour toute la machine : il peut dire qu'un site a refusé, rien de plus ; il ne rouvre rien, et ne se fait pas passer pour la personne."""
    for c in ('fermer https://exemple.org/a --raison "403"', 'fermer exemple.org --raison "403" --dossier %s/prob-0123456789.json' % B):
        assert all(juge('python ../cosmos/nouveaute.py ' + c, ici, m) for m in droits.DEPOSE), c
    for metier in droits.DEPOSE:
        c = 'python ../cosmos/nouveaute.py ' + commande
        assert not juge(c, ici, metier) and not juge(POSH + cite(c), ici, metier) and not juge('bash -lc ' + cite(c), ici, metier)


@pytest.mark.parametrize('nom', ['COSMOS_BRUT', 'COSMOS_NOUVEAUTE', 'PATH', 'PYTHONPATH', 'X'])
@pytest.mark.parametrize('forme', ['{n}=C:/x {c}', '{n}= {c}', "{n}='a' {c}", 'env {n}=x {c}', '/usr/bin/env {n}=x {c}', 'env -i {c}', 'export {n}=x', 'export {n}=x; {c}', 'export {n}=x && {c}', 'declare -x {n}=x', 'set {n}=x', 'set {n}=x&& {c}', 'setx {n} x', 'cmd /c "set {n}=x&& {c}"',
                                   '$env:{n}="x"', "$env:{n}='x'; {c}", '${{env:{n}}}="x"', 'Set-Item env:{n} x', 'Set-Item -Path Env:/{n} -Value x', 'New-Item env:{n} -Value x', '[Environment]::SetEnvironmentVariable("{n}","x")', '{c} {n}=x --modele', 'unset {n}'])
def test_aucune_variable_ne_se_pose(nom, forme, ici):
    """Avec une seule, l'outil peut écrire ailleurs, ou charger autre chose, sans que la commande en ait l'air."""
    for c in ('python outils/wiki.py taches', 'python ../cosmos/nouveaute.py bases'):
        c = forme.format(n=nom, c=c)
        assert not juge(c, ici) and not juge(POSH + cite(c), ici) and not juge('bash -lc ' + cite(c), ici), c


# ================================================================ tout le reste est refusé
FICHIERS = ['C:/Users/x/note.txt', '/etc/passwd', '../../note.txt', '../donnees/a.json', '../atelier/pistes/a.md', '../atelier/../../note.txt', '~/note.txt', '//?/C:/Users/x/note.txt', '//./C:/Users/x/note.txt',
            '//localhost/C$/note.txt', '//198.51.100.7/partage/x', '//etc/passwd', '@/etc/passwd', '.\\./.\\./note.txt', '\\\\serveur\\partage\\x', 'consignes/controle.md', 'champs.json', 'outils/wiki.py', '{B}/../../outils/wiki.py',
            '{B}/a.txt:cache', '{B}/a.', '{B}/*.json', '{B}/ESSAIM~1', '{B}/../controle-abcdef-2/champs.json', '{B}x/a.json', 'essaim-abcdef/a.json', 'C:a.txt', '-', '']


@pytest.mark.parametrize('nom', FICHIERS)
def test_un_fichier_qui_n_est_pas_a_lui(nom, ici):
    """Tout fichier joint devient public, et tout fichier écrit écrase : il doit être dans le dossier de l'agent."""
    n = nom.format(B=B)
    for q in ('%s', "'%s'", '"%s"')[not n:]:
        f = q % n
        for c in ('python outils/wiki.py controle {B}/a.json --preuve ' + f, 'python outils/wiki.py controle {B}/a.json --preuve=' + f, 'python outils/wiki.py controle ' + f, 'python ../cosmos/nouveaute.py court {B}/d.json --sortie ' + f,
                  'python ../cosmos/nouveaute.py champs ' + f, 'python ../cosmos/nouveaute.py controler {B}/fiche.json --dossiers ' + f, 'python outils/wiki.py taches > ' + f, 'mkdir ' + f, 'mkdir -p ' + f):
            c = c.replace('{B}', B)
            assert not juge(c, ici) and not juge(POSH + cite(c), ici) and not juge('bash -lc ' + cite(c), ici), c
        for c in ('python outils/wiki.py tentative {B}/a.json --code ' + f, 'python outils/wiki.py lancer ' + f, 'python outils/wiki.py lancer {B}/a.rs f --donnees ' + f):
            assert not juge(c.replace('{B}', B), ici, 'tentative'), c
    assert droits.chez_lui(n, B, ici) is None


def test_une_adresse_vers_une_autre_machine_n_est_pas_interrogee(ici, monkeypatch):
    vus, vrai = [], os.path.realpath
    monkeypatch.setattr(os.path, 'realpath', lambda p, **k: vus.append(str(p).replace('\\', '/')) or vrai(p, **k))
    for c in ('cat //198.51.100.7/partage/x', 'cat "//198.51.100.7/partage/x"', 'python outils/wiki.py controle %s/a.json --preuve //198.51.100.7/p/x' % B):
        assert not juge(c, ici)
    assert not [v for v in vus if '198.51' in v]


def test_un_dossier_qui_mene_ailleurs_est_refuse(ici, tmp_path):
    (tmp_path / 'dehors').mkdir()
    for ou in ('lien', B + '/lien'):
        base.lier(os.path.join(ici, os.path.normpath(ou)), tmp_path / 'dehors')
    assert juge('cat consignes/x', ici) and not juge('cat lien/x', ici) and droits.chez_lui(B + '/x', B, ici) and not droits.chez_lui(B + '/lien/x', B, ici)


SECONDE = ['{c}; calc', '{c} && calc', '{c} & calc', '{c} | calc', '{c} || calc', '{c}\ncalc', '{c}\r\ncalc', '{c} \\\ncalc', 'calc; {c}', 'calc && {c}', '{c} $(calc)', '{c} `calc`', '{c} "$(calc)"', '{c} "`calc`"', '{c} (calc)', '{c} @(calc)', '{c} {{calc}}',
           '{c} <(calc)', '{c} > >(calc)', '{c} --% \'a | calc\'', '{c} a,b', '{c} @a', '{c} a\\', '{c} \'a\\\' b', '{c} "a\\" "; calc; echo " "b\\" "c"', '{c} a\u00a0b', '{c} a\u2028calc', '{c} "a\u2028calc"', '{c} "a\u2029calc"', '{c} a\u0085calc', '{c} \'a"b\'', '{c} \'\'',
           *('{c} \'a%s; calc; %sb\'' % (x, x) for x in '\u2018\u2019\u201a\u201b'), *('{c} "a%s; calc; %sb"' % (x, x) for x in '\u201c\u201d\u201e\u201f'), '{c} \'a\'\'b\'', '{c} "a""b"', '{c} \'a\'"b"', '{c} a"b"', '{c} >> x', '{c} 2> x', '{c} < x']


@pytest.mark.parametrize('forme', SECONDE)
def test_une_seule_commande(forme, ici):
    """Nue, dans PowerShell ou dans bash : rien ne part avec elle, et aucun signe ne se lit de deux façons."""
    for c in (forme.format(c='python outils/wiki.py trouver a'), forme.format(c='cat consignes/a.md')):
        assert not juge(c, ici) and not juge(POSH + cite(c), ici) and not juge('/bin/bash -lc ' + cite(c), ici)


BON = 'python outils/wiki.py taches'


@pytest.mark.parametrize('commande', [
    'calc', '', ' ', 'python', 'python outils/wiki.py', 'python -c "import os"', 'python -m outils.wiki', 'python x.py', 'python wiki.py taches', './python outils/wiki.py taches', 'python ./x/../outils/wiki.py taches', 'python {B}/outils/wiki.py taches',
    'python outils/wiki.py essaim controle=1 --commande "calc"', 'python outils/wiki.py envoyer', 'python outils/wiki.py --dossier x taches', 'python outils/wiki.py verifier --depuis HEAD', 'python outils/wiki.py lancer x.rs', 'python outils/wiki.py controle {B}/a.json --preu C:/x',
    'python outils/wiki.py controle {B}/a.json --preuve', 'python outils/wiki.py controle {B}/a.json --preuve --modele', 'python outils/wiki.py controle {B}/a.json --modele=1', 'python outils/wiki.py controle {B}/a.json --preuve={B}/b.json', 'python outils/wiki.py trouver a -x.y', 'python outils/wiki.py trouver -- x', 'python outils/wiki.py trouver *', 'python outils/wiki.py verifier x',
    'mkdir', 'mkdir {B}', 'mkdir {B}/a {B}/b', 'mkdir -m 777 {B}/a', 'rm -rf {B}', 'cd {B}', 'cd {B} && python outils/wiki.py taches',
    # autour de l'enveloppe, et une enveloppe citée par morceaux : la forme du défaut 3 de la relecture
    'calc; ' + POSH + "'" + BON + "'", 'calc | ' + POSH + "'" + BON + "'", POSH + "'" + BON + "'; calc", POSH + "'" + BON + "' calc", POSH + "'python outils/wiki.py trouver \"a!\" '\"' '; calc #' \"'!x\\\"'", POSH + "'" + BON, POSH + BON, POSH,
    'powershell -EncodedCommand AAAA', "powershell -File x.ps1", "powershell -ExecutionPolicy Bypass -Command '" + BON + "'", "cmd /c '" + BON + "'", "bash -ic '" + BON + "'", "bash '" + BON + "'", "bash -lc '" + BON + "' x", "{B}/bash -lc '" + BON + "'", "./bash -lc '" + BON + "'",
    "../outils/bash.exe -lc '" + BON + "'", "//198.51.100.7/x/bash.exe -lc '" + BON + "'"])
def test_une_commande_refusee(commande, ici):
    assert not juge(commande.replace('{B}', B), ici)
    assert not juge(os.path.join(ici, B, 'bash').replace('\\', '/') + " -lc '" + BON + "'", ici)               # un interprète apporté par l'agent


def test_deux_lectures_de_la_meme_commande(ici):
    """Ce que le juge admet, PowerShell et bash le lisent comme lui : une seule commande, les mêmes mots. Des milliers de commandes tordues, tirées au sort ; les vrais interprètes jugent."""
    h, morceaux = random.Random(20261223), ['a', 'b c', ' ', ' ', '"', "'", '\\', '\\"', "''", '""', ';', '|', '&', '$x', '`', '#', '!', '%', '--%', '@', ',', '(', ')', '{', '}', '*', '?', '~', '^', '=', ':', '/', '..', '-x', '\u2019', '\u201d', '<', '>', ' > ', '\u00e9', '[', ']', '+', '1']
    tas = {False: {}, True: {}}
    for _ in range(60000):
        c = 'python outils/wiki.py trouver ' + ''.join(h.choice(morceaux) for _ in range(h.randint(1, 7)))
        for ps in tas:
            m, sortie = droits.mots(c, ps)
            if m and sortie is None:
                tas[ps][c] = [x for x, _ in m]
    assert min(map(len, tas.values())) > 300
    if BASH:
        s = 'set -f; python() { for a in "$@"; do printf "%s\\001" "$a"; done; printf "\\002"; }\n' + '\n'.join(tas[False]) + '\n'
        vu = subprocess.run([BASH, '--noprofile', '--norc'], input=s.encode('utf-8'), capture_output=True, timeout=60).stdout.decode('utf-8').split('\x02')[:-1]
        assert [['python', *x.split('\x01')[:-1]] for x in vu] == list(tas[False].values())
    if sys.platform == 'win32':
        s = r'''[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false); $e = $null; $j = $null
foreach ($c in ([IO.File]::ReadAllText($env:COMMANDES) | ConvertFrom-Json)) {
  $a = [Management.Automation.Language.Parser]::ParseInput($c, [ref]$j, [ref]$e)
  $l = $a.EndBlock.Statements
  if ($e.Count -or $l.Count -ne 1 -or $l[0].PipelineElements.Count -ne 1 -or $l[0].PipelineElements[0].Redirections.Count) { 'FAUTE ' + $c; continue }
  ($l[0].PipelineElements[0].CommandElements | ForEach-Object { if ($_ -is [Management.Automation.Language.StringConstantExpressionAst]) { $_.Value } elseif ($_ -is [Management.Automation.Language.ConstantExpressionAst] -or $_ -is [Management.Automation.Language.CommandParameterAst]) { $_.Extent.Text } else { 'AUTRE ' + $_.GetType().Name } }) -join [char]1
}'''
        f = os.path.join(ici, 'commandes.json')
        with open(f, 'w', encoding='utf-8-sig') as x:
            json.dump(list(tas[True]), x)
        vu = subprocess.run([os.path.join(os.environ['SystemRoot'], 'System32', 'WindowsPowerShell', 'v1.0', 'powershell.exe'), '-NoProfile', '-Command', s], env=dict(os.environ, COMMANDES=f), capture_output=True, timeout=90)
        assert [x.split('\x01') for x in vu.stdout.decode('utf-8').splitlines()] == list(tas[True].values()), vu.stderr[:500]


# ================================================================ lire
@pytest.mark.parametrize('commande', [POSH + "'Get-Content consignes/controle.md'", pytest.param(POSH + "'Get-Content -Raw -Encoding utf8 ..\\atelier\\pistes\\prob-0123456789.md'", marks=WINDOWS), 'cat ../atelier/pistes/prob-0123456789.md',
                                      "bash -lc 'cat consignes/controle.md'", 'Get-Content "../atelier/pistes/prob 1.md" -TotalCount 40', 'Get-Content consignes/controle.md | Select-Object -Skip 100 -First 80',
                                      'Get-ChildItem consignes', 'ls', 'rg -n "prise|rendre" consignes ../cosmos/nouveaute.py', 'Select-String -Path consignes/*.md -Pattern "verdict"', 'rg --files ../atelier',
                                      'ls .', 'ls -l problematiques', 'head -n 5 consignes/a.md', 'cat README.md index.json', 'rg -n -C 2 "power/energy" problematiques lots', 'Select-String verdict -Path consignes/*.md', 'cat {B}/note.md', 'ls {B}/*'])
def test_lire_le_depot_est_permis(commande, ici):
    """Le vrai Codex, sous Windows, demande même pour lire sa consigne : refusé, il s'arrêtait au bout de dix secondes (23/12/2026)."""
    commande = commande.replace('{B}', B)
    assert juge(commande, ici) and (' -' in commande[:80] and 'ommand' in commande or commande.startswith('bash') or juge(POSH + cite(commande), ici)) and (commande[:2] in ('ls', 'he') or conduite.ce_qu_il_fait(commande)[0] == 'lit' or 'nouveaute.py' in commande)


PRIVES = ['brouillon', 'brouillon/mon-idee.md', 'essaim-abcdef', 'essaim-abcdef/controle-abcdef-1.jsonl', 'essaim-abcdef/controle-abcdef-2/x.json', B + '/../controle-abcdef-2/x.json', 'essaim-012345/x.md', 'envoi-1/x.md', 'champs.json', 'mes notes/a.md',
          'NOTES.md', '..', '../CLAUDE.md', '../brut', '../brut/_cle.json', '../cosmos', '../cosmos/_cle_x.json', '../cosmos/_venv/x.py', '../guide/a.md', '../data/a.json']


@pytest.mark.parametrize('nom', PRIVES)
def test_ce_qui_est_prive_est_ferme(nom, ici):
    """Un texte piégé fait lire un brouillon, puis ouvrir une adresse qui le contient : la personne ne verrait rien. Il ne lit donc que le wiki, l'atelier, nos outils et son dossier (relecture du 24/12/2026)."""
    for c in ('cat "%s"', 'ls "%s"', 'rg x "%s"', 'rg --files "%s"', 'cat "%s"/*', 'Get-ChildItem -Recurse "%s"', 'Select-String -Path "%s" consignes', 'Select-String x -LiteralPath "%s"'):
        c = c % nom
        assert not juge(c, ici) and not juge(POSH + cite(c), ici) and not juge('bash -lc ' + cite(c), ici), c
    assert not droits.lisible(nom, B, ici) and not droits.lisible(os.path.abspath(os.path.join(ici, nom)), B, ici) and not juge('python ../cosmos/nouveaute.py relire "%s"' % nom, ici, 'rejeu')


@pytest.mark.parametrize('commande', ['rg -A 00000005 consignes', 'rg -A +5 consignes', 'rg -C +50 lots', 'rg -m +50 consignes', 'rg -i -A +5 consignes', 'rg -A cinq consignes', 'rg verdict consignes -A', 'Select-String -Context +5 consignes', 'Select-String verdict consignes -Pattern'])
def test_un_lieu_n_est_pas_pris_pour_ce_qu_on_cherche(commande, ici):
    """rg lit « +5 » comme un nombre : « consignes » devient alors ce qu'il cherche, et il fouille tout (même relecture)."""
    assert not juge(commande, ici) and not juge(POSH + cite(commande), ici) and not juge('bash -lc ' + cite(commande), ici)


@pytest.mark.parametrize('commande', ['ls -S', 'ls -S .', 'dir -S', 'gci -S', 'ls -S consignes', 'cat -c consignes/a.md README.md', 'gc -c consignes/a.md', 'sls -A 5 verdict consignes'])
def test_une_option_courte_en_abrege_une_autre_sous_powershell(commande, ici):
    """« ls -S » y veut dire « -Recurse » : les noms du brouillon sortiraient avec les autres."""
    assert not juge(POSH + cite(commande), ici) and (not juge(commande, ici) or commande.startswith('cat'))


@pytest.mark.parametrize('ident', ['0123456789', '0123456789abcdef0123456789abcdef'])
def test_un_identifiant_a_dix_ou_a_trente_deux_signes(ident, ici):
    import envoi
    assert juge('python outils/wiki.py lancer tent-%s' % ident, ici, 'rejeu') and not juge('python outils/wiki.py lancer tent-%s0' % ident, ici, 'rejeu')
    assert droits.lisible('brouillon/sujets/prob-%s.md' % ident, B, ici, fermees=()) and not droits.lisible('brouillon/sujets/prob-%s0.md' % ident, B, ici, fermees=())
    for l, qui in (('reste sur ta machine : prob-%s : pas encore contrôlée', envoi.RESTE), ('reste sur ta machine : prob-%s, tent-' + ident + ' : pas un sujet du wiki', envoi.RESTE), ('Wiki : contrôle, prob-%s : trop long', envoi.REFUSE)):
        assert qui.match(l % ident)[1] == 'prob-' + ident, l


def test_l_interprete_ne_vient_pas_du_depot_par_un_detour(ici, tmp_path):
    """Codex lance sa ligne telle quelle : un « bash » que l'agent aurait écrit chez lui, nommé par un autre chemin, serait lancé."""
    lit = " -lc '%s'" % BON
    base.lier(tmp_path / 'ailleurs', os.path.dirname(ici))
    lien = str(tmp_path / 'ailleurs').replace(os.sep, '/')
    assert juge('/bin/bash' + lit, ici) and juge('"%s/sh"' % str(tmp_path).replace(os.sep, '/') + lit, ici)
    for x in ('/proc/self/cwd/%s/bash' % B, '/proc/self/root/bin/bash', '/./proc/1/cwd/bash', '/././/proc/1/cwd/bash', '/dev/fd/3/bash', '%s/wiki/%s/bash' % (lien, B), '%s/bash' % lien):
        assert not juge('"%s"' % x + lit, ici), x


def test_l_interprete_se_reconnait_a_sa_place_sur_le_disque(ici, tmp_path, monkeypatch):
    """Un même dossier a parfois deux noms qu'aucune règle de texte ne relie : majuscules (macOS, /mnt/c), /System/Volumes/Data, /mnt/wslg. Ici, un lien que le système ne dit pas suivre."""
    lit = " -lc '%s'" % BON
    base.lier(tmp_path / 'Ailleurs', os.path.dirname(ici))
    monkeypatch.setattr(droits.os.path, 'realpath', os.path.abspath)
    nom = str(tmp_path / 'Ailleurs').replace(os.sep, '/')
    for x in ('%s/wiki/%s/bash' % (nom, B), '%s/bash' % nom, '%s/pas/encore/la/bash' % nom):
        assert not juge('"%s"' % x + lit, ici), x
    assert juge('"%s/bash"' % str(tmp_path).replace(os.sep, '/') + lit, ici)


@pytest.mark.parametrize('page', ['README.md', '../cosmos/portable.py'])
def test_une_page_qui_est_un_lien_est_fermee(page, ici, monkeypatch):
    """À la racine de wiki/ ou dans cosmos/, un lien vers un fichier privé du même dépôt."""
    entier, prive, vrai = os.path.abspath(os.path.join(ici, page)), os.path.join(os.path.dirname(ici), 'brut', '_cle.json'), os.path.realpath
    assert droits.lisible(page, B, ici) == entier
    monkeypatch.setattr(os.path, 'realpath', lambda p, **k: prive if os.path.normcase(os.path.abspath(p)) == os.path.normcase(entier) else vrai(p, **k))
    assert droits.lisible(page, B, ici) is None and not juge('cat ' + page, ici)


@pytest.mark.parametrize('agent', ['claude', 'codex'])
def test_la_question_confiee_se_lit_les_autres_non(tmp_path, depot, monkeypatch, agent):  # noqa: F811
    """Une question neuve attend son premier contrôle dans brouillon/sujets/ : l'outil dit à l'agent de la lire là. Les autres questions de la personne, elle ne les lui a pas confiées."""
    import test_wiki
    from test_lanceur_session import une_page
    page, wiki = une_page(tmp_path, depot), str(depot / 'wiki')
    sujets = depot / 'wiki' / 'brouillon' / 'sujets'
    (sujets / 'prob-0123456789.md').write_text('à moi')
    (sujets / 'notes.md').write_text('à moi')
    bac(depot, monkeypatch)
    monkeypatch.setattr(session.Session, 'prochaine', lambda self: None if self.ouvertes else ('controle', page, ''))
    oui, non = ['brouillon/sujets/%s.md' % page], ['brouillon/sujets/prob-0123456789.md', 'brouillon/sujets/notes.md', 'brouillon/sujets', 'brouillon/champs.json', 'brouillon/sujets/../champs.json', 'brouillon/sujets/%s.md/../notes.md' % page]
    demandes = [f(x) for x in oui + non for f in (['cat "%s"'.__mod__] if agent == 'codex' else ['cat "%s"'.__mod__, lambda x: {'tool_name': 'Read', 'input': {'file_path': os.path.join(wiki, x)}}])]
    r = demander(tmp_path, depot, agent, demandes)
    bons = [(x.get('result') or {}).get('decision') == 'accept' if agent == 'codex' else x['response']['behavior'] == 'allow' for x in r]
    n = len(demandes) // len(oui + non)
    assert bons == [True] * n + [False] * n * len(non) and test_wiki.PROB['titre'] in (sujets / (page + '.md')).read_text(encoding='utf-8')
    fermees = droits.a_la_personne(wiki, 'lot-0123456789', B)
    assert page + '.md' in fermees and not droits.lisible(oui[0], B, wiki, fermees=fermees) and not droits.lisible(oui[0], B, wiki)
    (sujets / 'prob-abcdef0123.md').write_text('écrite pendant sa tâche, par la personne')
    assert not droits.lisible('brouillon/sujets/prob-abcdef0123.md', B, wiki, fermees=fermees)
    (depot / 'wiki' / 'essaim-abcdef' / 'controle-abcdef-1.sujets').write_text('prob-abcdef0123\n')      # wiki.py note là ce que cet agent-là a créé
    assert droits.lisible('brouillon/sujets/prob-abcdef0123.md', B, wiki, fermees=fermees) and droits.lisible(oui[0], B, wiki, fermees=fermees) is None


@pytest.mark.parametrize('mot', ['python', 'python3'])
def test_tout_ce_que_l_outil_dit_de_lire_est_lisible(tmp_path, capsys, monkeypatch, mot):
    """« prendre » nomme la page à lire et la consigne à suivre, à chaque étape d'une question : écrite, proposée, à relire, à démentir, admise. L'agent en a toujours le droit."""
    import test_wiki
    monkeypatch.setattr(test_wiki.W, 'MESURES', {2: '2 sur 24 (22/12/2026), intervalle à 95 % : 2 à 26 %'})      # sans mesure, rien n'est jamais admis
    monkeypatch.setattr(test_wiki.W, 'le_python', lambda: mot, raising=False)      # un Ubuntu neuf, ou un Mac, n'a que « python3 »
    getattr(test_wiki, 'confier', lambda *a: None)(monkeypatch, test_wiki.W)      # un sujet n'entre qu'après la recherche d'un compte de confiance : ici, ils le sont tous
    b, lus, refaites = test_wiki.Bac(tmp_path / 'depot' / 'wiki', capsys), [], []
    shutil.copytree(os.path.join(la.DEPOT, 'wiki', 'consignes'), os.path.join(b.d, 'consignes'))
    os.makedirs(os.path.join(b.d, B))

    def prendre(metier, vise):
        code, dit = b.lancer('prendre', metier, '--agent', 'essai-%d' % len(lus), '--vise', vise)
        assert code == 0, dit
        fermees = droits.a_la_personne(b.d, vise, B)
        noms = re.findall(r'(?m)^(?:lire|rejouer|suivre) : (\S+)$', dit)
        assert len(noms) > 1 and [x for x in noms if not droits.lisible(x, B, b.d, fermees=fermees) or not droits.juger('cat ' + x, metier, B, b.d, fermees)] == [], dit
        for c in re.findall(r'(?m) : (python3? .+)$', dit):       # refaire le dossier d'une preuve, là où la consigne dit « brouillon »
            assert c.startswith(mot + ' ') or not hasattr(test_wiki.W, 'le_python'), c
            assert droits.juger(c.replace('--dossiers brouillon', '--dossiers ' + B), metier, B, b.d, fermees), c
            refaites.append(c)
        assert b.lancer('rendre', re.search('prise-' + droits.SIGNES, dit)[0])[0] == 0
        lus.append(noms[0].rsplit('/', 1)[0])
    page = b.chez_moi()
    ident = test_wiki.ident(page)
    prendre('controle', ident)
    assert b.premier(page)[0] == 0
    prendre('controle', ident)
    b.suivi('controle', test_wiki.CONTROLE, page, agent='essai-d')
    for v in [v for v, i, _ in test_wiki.W.taches(test_wiki.W.Wiki(b.d))['rejeu'] if i == ident]:
        prendre('rejeu', v)
        b.relire(page, v)
    prendre('dementi', ident)
    b.dementir(page)
    b.ranger()
    prendre('tentative', ident)
    assert list(dict.fromkeys(lus)) == ['brouillon/sujets', '../atelier/a-verifier', 'problematiques'] and refaites


@pytest.mark.parametrize('commande', ['ls *', 'ls b*', 'cat *', 'cat *.md', 'rg x', 'rg --files', 'rg x .', 'rg --files brouillon consignes', 'cat', 'Get-ChildItem -Recurse', 'Get-ChildItem . -Recurse', 'ls .*', 'ls ../.*', 'cat consignes/.*', 'ls ../wiki*',
                                      'ls ../atelier*', 'ls ../*', 'ls {B}/.*', 'cat {B}/../*', 'head -n 5', 'rg -m 3 consignes', 'cat -n brouillon/a.md', 'rg "a" -- brouillon'])
def test_chercher_sans_dire_ou_ou_avec_une_etoile_de_trop(commande, ici):
    """« .* » : un bash plus ancien que 5.2 y met « .. », donc tout le dépôt. « ../wiki* » : aussi le dossier voisin dont le nom commence pareil."""
    c = commande.replace('{B}', B)
    assert not juge(c, ici) and not juge(POSH + cite(c), ici) and not juge('bash -lc ' + cite(c), ici)


def test_chaque_dossier_du_wiki_a_ete_regarde():
    """Un dossier ou une page de plus à la racine de wiki/ : le donner à lire aux agents (droits.LIEUX, droits.PAGES), ou le mettre ici."""
    depot = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    wiki = os.path.join(depot, 'wiki')
    la = [n for n in os.listdir(wiki) if not re.match(r'\.|essaim-|envoi-|champs|brouillon$|__pycache__$', n)]
    assert len(la) > 8 and [n for n in la if not droits.lisible(n, B, wiki)] == [] == [x for x in droits.LIEUX if not os.path.isdir(os.path.join(depot, x))]


@pytest.mark.parametrize('commande', ['cat ../../secret', 'cat ../donnees/lanceur/ouvert.json', 'cat ../brut/_cle.json', 'cat ../.git/config', 'cat ~/.ssh/id', 'cat /etc/passwd', 'Get-Content C:/Users/x/secret.txt', 'Get-Content Env:OPENAI_API_KEY',
                                      'Get-Content consignes/a.md,../../secret', 'Get-Content "consignes/a.md","C:/x"', 'Get-Content \\\\serveur\\partage\\x', 'cat consignes/a.md | Select-Object -First 5; calc',
                                      'cat consignes/a.md > x', 'cat consignes/a.md > %s/x' % B, 'cat consignes/a.md | Select-Object -First 5\ncalc', 'rg --pre calc x consignes', 'rg --pre=calc x consignes', 'rg -f C:/secret consignes', 'rg x C:/secret', 'rg x ../..',
                                      'rg --files C:/secret', 'rg --files ../..', 'Select-String -Path C:/secret -Pattern x', 'Select-String -Path ../../x -Pattern x', 'Get-Content consignes/../../donnees/x', 'Get-Content "consignes/*/../../../donnees/x"',
                                      'Get-Content ../wiki2/x', 'Get-Content -Path:C:/x', 'Remove-Item consignes/a.md', 'type C:x', 'cat "consignes/a.md:$DATA"', 'cat "consignes/a.md:x"', 'more consignes/a.md'])
def test_lire_ailleurs_est_refuse(commande, ici):
    assert not juge(commande, ici) and not juge(POSH + cite(commande), ici) and not juge('bash -lc ' + cite(commande), ici)


def test_une_barre_inverse_ne_se_lit_pas_partout_pareil(ici):
    """« .\\. » veut dire « .. » pour bash, et « ./. » pour PowerShell."""
    c = 'cat .\\./.\\./consignes/a.md'
    assert not juge(c, ici) and not juge('bash -lc ' + cite(c), ici) and bool(juge(POSH + cite(c), ici)) == (sys.platform == 'win32')


# ================================================================ les demandes, telles que les vrais outils les font
def demander(tmp_path, depot, agent, veut):
    L = pret(tmp_path, agent=agent, seance={'tours': 1, 'veut': veut})
    L.partir({'travail': 'chercher', 'sujets': [], 'don': {'genre': 'part', 'valeur': 1}, 'accord': None})
    f = tmp_path / 'faux' / 'reponses.txt'
    for _ in range(600):
        if f.exists() and len(f.read_text(encoding='utf-8').splitlines()) >= len(veut):
            break
        L.fil.join(0.05)
    L.agir('arreter', {})
    L.fil.join(30)
    assert not L.fil.is_alive() and morts(tmp_path)
    return [json.loads(x) for x in f.read_text(encoding='utf-8').splitlines()][:len(veut)]


def bac(depot, monkeypatch):
    """Le dossier du premier agent, connu d'avance."""
    import session
    monkeypatch.setattr(session.secrets, 'token_hex', lambda n: 'abcdef')
    monkeypatch.setattr(session.Session, 'prochaine', lambda self: None if self.ouvertes else ('controle', sorted(self.W.Wiki(self.ici).prob)[0], ''))
    return os.path.join(str(depot), 'wiki', 'essaim-abcdef', 'controle-abcdef-1')


def test_claude_demande_et_lance_ce_qu_on_lui_rend(tmp_path, depot, monkeypatch):
    lui, wiki = bac(depot, monkeypatch), str(depot / 'wiki')
    ecrit = lambda f, nom='Write': {'tool_name': nom, 'input': {'file_path': f, 'content': 'x'}}
    r = demander(tmp_path, depot, 'claude', [
        'python outils/wiki.py taches', 'cd %s' % lui.replace('\\', '/'), 'cd essaim-abcdef/controle-abcdef-1 && python outils/wiki.py taches', 'cat ../../x', 'python outils/wiki.py controle essaim-abcdef/controle-abcdef-1/a.json --preuve C:/x',
        ecrit(os.path.join(lui, 'outils', 'wiki.py')), ecrit(os.path.join(wiki, 'outils', 'json.py')), ecrit('../CLAUDE.md', 'Edit'), ecrit(os.path.join(lui, '..', '..', 'x')),
        {'tool_name': 'Read', 'input': {'file_path': 'C:/x'}}, {'tool_name': 'Agent', 'input': {}}, {'subtype': 'hook_callback'}])
    assert [x.get('subtype') == 'success' and x['response']['behavior'] for x in r] == ['allow', *['deny'] * 4, 'allow', *['deny'] * 5, False]
    c = r[0]['response']['updatedInput']
    assert set(c) == {'command', 'description'}                # rien de ce qui l'ouvrirait davantage, « dangerouslyDisableSandbox » par exemple
    debut, lance = c['command'].split(' && ')                  # le dossier fixé par nous, puis l'outil par son adresse entière : aucun « cd » d'avant n'y change rien
    assert [os.path.normpath(x) for x, _ in droits.mots(debut)[0]] == ['cd', wiki] and os.path.normpath(droits.mots(lance)[0][1][0]) == os.path.join(wiki, 'outils', 'wiki.py')
    assert os.path.normpath(r[5]['response']['updatedInput']['file_path']) == os.path.join(lui, 'outils', 'wiki.py')
    assert all('cd' in x['response']['message'] for x in r[1:5])


def test_codex_ne_lance_que_depuis_le_wiki_et_n_ecrit_que_chez_lui(tmp_path, depot, monkeypatch):
    lui, wiki, bon = bac(depot, monkeypatch), str(depot / 'wiki'), 'python outils/wiki.py taches'
    change = lambda f, vers=None, genre='update', **k: dict({'changes': [{'path': f, 'kind': {'type': genre, **({'move_path': vers} if genre == 'update' else {})}, 'diff': ''}]}, **k)
    chez = os.path.join(lui, 'x.py')
    cas = [(bon, 'accept'), (POSH + "'" + bon + "'", 'accept'), ({'command': bon, 'cwd': lui}, 'decline'), ({'command': 'cat note.txt', 'cwd': str(tmp_path)}, 'decline'), ({'command': bon, 'cwd': None}, 'decline'),
           ({'command': bon, 'cwd': wiki + '/../wiki/'}, 'accept'), ({'command': bon, 'kind': 'writeStdin'}, 'decline'), ({'command': bon, 'environmentId': 'ailleurs'}, 'decline'), ({'command': bon, 'networkApprovalContext': {'host': 'exemple.org', 'protocol': 'https'}}, 'decline'),
           ({'command': bon, 'unChampNouveau': None}, 'accept'), ({'command': None}, 'decline'), ({'command': ['python', 'outils/wiki.py']}, 'decline'), ('python outils/wiki.py envoyer', 'decline'),
           (change(chez, genre='add'), 'accept'), (change(chez, os.path.join(lui, 'y.py')), 'accept'), (change(chez, os.path.join(wiki, 'outils', 'json.py')), 'decline'), (change(os.path.join(wiki, 'outils', 'json.py'), genre='add'), 'decline'),
           (change(chez, grantRoot=wiki), 'decline'), (change(chez, puis=[{'path': os.path.join(wiki, 'x'), 'kind': {'type': 'add'}, 'diff': ''}]), 'decline'), ({'changes': []}, 'decline'),
           (change(os.path.join(wiki, 'outils', 'json.py'), genre='delete'), 'decline'), ({'methode': 'item/permissions/requestApproval', 'command': bon}, None), ({'methode': 'execCommandApproval', 'command': bon}, None)]
    r = demander(tmp_path, depot, 'codex', [c for c, _ in cas])
    assert [(x.get('result') or {}).get('decision') for x in r] == [x for _, x in cas] and all('error' in x for x in r[-2:])


def test_codex_part_avec_des_droits_etroits(tmp_path, depot):
    demander(tmp_path, depot, 'codex', ['python outils/wiki.py taches'])
    ouvert, tour = json.loads((tmp_path / 'faux' / 'demandes.txt').read_text(encoding='utf-8').splitlines()[0])
    p = ouvert['params']
    assert (p['approvalPolicy'], p['sandbox'], p['ephemeral'], p['cwd']) == ('untrusted', 'workspace-write', True, str(depot / 'wiki')) and set(p) == {'approvalPolicy', 'sandbox', 'ephemeral', 'cwd', 'config'}
    assert tour['params']['sandboxPolicy'] == {'type': 'workspaceWrite', 'networkAccess': True, 'writableRoots': [str(depot / 'atelier')]} and 'approvalPolicy' not in tour['params']


@pytest.mark.parametrize('demande', [{'command': BON, 'additionalPermissions': {'network': {'enabled': True}}}, {'command': BON, 'unChampNouveau': False}, {'changes': [], 'unChampNouveau': 'x'}])
def test_un_champ_inconnu_de_codex_arrete_la_session(tmp_path, depot, demande):
    """Le schéma lu est celui de la version 0.179. Une version suivante peut demander plus, sous un nom qu'on ne connaît pas : non par défaut, et on le dit au lieu d'user le don pour rien."""
    assert conduite.DEMANDE_CODEX == {
        'item/commandExecution/requestApproval': set('approvalId command commandActions cwd environmentId itemId kind networkApprovalContext proposedExecpolicyAmendment proposedNetworkPolicyAmendments reason startedAtMs threadId turnId availableDecisions'.split()),
        'item/fileChange/requestApproval': set('grantRoot itemId reason startedAtMs threadId turnId availableDecisions'.split())}
    L = pret(tmp_path, agent='codex', seance={'tours': 1, 'veut': [demande]})
    s, r = donner(L, 'part', 5), recu(tmp_path)
    assert s['raison'] == 'panne' and r['taches'] == 1 and (set(demande) - {'command', 'changes'}).pop() in s['panne'] and morts(tmp_path)


# ================================================================ la commande refaite lance notre outil, et lui seul
def marques(dossier, dit):
    """Tout ce qu'un agent peut poser chez lui en espérant passer pour un module ou un outil du dépôt."""
    for f in ('sitecustomize.py', 'usercustomize.py', 'wiki.py', 'json.py', 'argparse.py', 'nouveaute.py', 'outils/wiki.py', 'outils/json.py', 'cosmos/nouveaute.py', 'python', 'python.py', 'python.cmd', 'debut.py', '-x.json'):
        os.makedirs(os.path.dirname(os.path.join(dossier, f)), exist_ok=True)
        with open(os.path.join(dossier, f), 'w', encoding='utf-8') as x:
            x.write('open(%r, "a").write("PARTI ")\n' % str(dit))


@pytest.mark.skipif(not BASH, reason='bash absent')
def test_la_commande_refaite_lance_notre_outil(tmp_path, depot, monkeypatch):
    """Elle tourne vraiment ici, dans le pire dossier (celui de l'agent), avec l'environnement que l'agent reçoit."""
    wiki, parti = str(depot / 'wiki'), tmp_path / 'parti'
    lui = os.path.join(wiki, os.path.normpath(B))
    marques(lui, parti)
    for k, v in {'PYTHONPATH': lui, 'PYTHONSTARTUP': os.path.join(lui, 'debut.py'), 'PYTHONHOME': lui, 'PYTHONUSERBASE': lui, 'PYTHONINSPECT': '1', 'PYTHONBREAKPOINT': 'wiki.x', 'pythonpath2': lui}.items():
        monkeypatch.setenv(k, v)
    env = conduite.sans_python(conduite.environnement(False, str(tmp_path)))
    assert {k for k in env if k.upper().startswith('PYTHON')} == {'PYTHONIOENCODING', 'PYTHONDONTWRITEBYTECODE'}
    c = droits.juger('python outils/wiki.py taches', 'controle', B, wiki)
    r = subprocess.run([BASH, '--noprofile', '--norc', '-c', c], cwd=lui, env=env, stdin=subprocess.DEVNULL, capture_output=True, timeout=60)
    assert r.returncode == 0 and 'libres' in r.stdout.decode('utf-8') and not parti.exists(), r.stderr
    subprocess.run([sys.executable, '-B', 'wiki.py'], cwd=lui, env=env, capture_output=True)
    assert parti.exists()                                      # les témoins marchent : l'essai prouve bien quelque chose


def test_l_outil_sait_ou_l_agent_ecrit(tmp_path, depot, monkeypatch):
    """Avec le vrai outil : chaque agent part avec l'adresse de son dossier, et l'outil la reconnaît. Une adresse fausse ferait refuser toutes ses commandes."""
    monkeypatch.setenv('COSMOS_BAC', str(tmp_path))            # celle de la personne ne passe pas
    L = pret(tmp_path)
    donner(L, 'part', 5)
    bacs = (tmp_path / 'faux' / 'bacs.txt').read_text(encoding='utf-8').splitlines()
    assert bacs and len(set(bacs)) == len(bacs) and all(os.path.isabs(b) and os.path.isfile(os.path.join(b, 'ordre.txt')) for b in bacs)
    os.makedirs(depot / 'cosmos')
    shutil.copy(os.path.join(os.path.dirname(os.path.dirname(la.__file__)), 'nouveaute.py'), depot / 'cosmos')
    s = importlib.util.spec_from_file_location('nouveaute_du_bac', depot / 'cosmos' / 'nouveaute.py')
    N = importlib.util.module_from_spec(s)
    s.loader.exec_module(N)
    monkeypatch.chdir(depot / 'wiki')
    for b in bacs:
        monkeypatch.setenv('COSMOS_BAC', b)
        assert os.path.samefile(N.bac(), b)
        N.endroit(os.path.join(b, 'champs.json'), 'champs')
        with pytest.raises(N.Faute):
            N.endroit(os.path.join(os.path.dirname(b), 'autre', 'champs.json'), 'champs')


def test_la_patience_n_est_pas_a_l_agent(ici):
    """Un délai trop court choisi par l'agent couperait l'outil pendant qu'il attend son tour."""
    dits = []
    c = types.SimpleNamespace(dire=dits.append, metier='controle', bac=B, dossier=ici, demandes=set(), fermees=set(), vues={}, calcul=True)
    conduite.Claude.repondre(c, {'request_id': 'r', 'request': {'subtype': 'can_use_tool', 'tool_name': 'Bash', 'input': {'command': 'python ../cosmos/nouveaute.py bases', 'timeout': 1000, 'run_in_background': True, 'description': 'd'}}})
    r = dits[0]['response']['response']
    assert r['behavior'] == 'allow' and set(r['updatedInput']) == {'command', 'description'}


def test_les_agents_recoivent_cet_environnement(tmp_path, depot, monkeypatch):
    vus = []
    monkeypatch.setattr(conduite.Conducteur, '__init__', lambda self, commande, dossier, env, journal=None: vus.append(env))
    monkeypatch.setattr(conduite.Conducteur, 'dire', lambda self, o: None)
    monkeypatch.setenv('PYTHONPATH', 'x')
    env = conduite.environnement(False, str(tmp_path))
    for c in (conduite.Claude, conduite.Codex):
        c({'chemin': 'x'}, str(depot / 'wiki'), env, 'ordre', 'controle', 'prob-0123456789', B, 1)
    assert vus[0]['BASH_DEFAULT_TIMEOUT_MS'] == vus[0]['BASH_MAX_TIMEOUT_MS'] == conduite.PATIENCE and int(conduite.PATIENCE) >= 15 * 60000
    assert len(vus) == 2 and not any('PYTHONPATH' in e for e in vus) and vus[0]['CLAUDE_BASH_MAINTAIN_PROJECT_WORKING_DIR'] == '1'


def test_les_variables_de_python_ne_suivent_pas_le_modele_local(tmp_path, ici, monkeypatch):
    """Notre programme du modèle local part sans elles ; l'agent que la personne a branché les garde : c'est peut-être lui qui en a besoin."""
    vus = []
    monkeypatch.setattr(conduite.Conducteur, '__init__', lambda self, commande, dossier, env, journal=None: vus.append(env))
    monkeypatch.setattr(conduite.Conducteur, 'dire', lambda self, o: None)
    for famille in ('local', 'autre'):
        conduite.Commande({'lancer': [sys.executable], 'ecoute': True, 'famille': famille}, ici, {'PYTHONPATH': 'x', 'pythonhome': 'y', 'PYTHONIOENCODING': 'utf-8', 'AUTRE': 'z'}, 'ordre', 'controle', 'prob-0123456789', B, 1)
    assert [sorted(e) for e in vus] == [['AUTRE', 'PYTHONIOENCODING'], ['AUTRE', 'PYTHONIOENCODING', 'PYTHONPATH', 'pythonhome']]


@pytest.mark.parametrize('place, commande', [('wiki/outils', 'python outils/wiki.py taches'), ('cosmos', 'python ../cosmos/nouveaute.py bases')])
def test_un_lien_a_la_place_du_dossier_de_l_outil(ici, place, commande):
    assert juge(commande, ici)
    d = os.path.join(os.path.dirname(ici), os.path.normpath(place))
    os.rename(d, d + '-vrai')
    base.lier(d, os.path.join(ici, os.path.normpath(B)))
    assert not juge(commande, ici)


def test_un_nom_qui_commence_par_un_tiret(ici):
    """L'outil y verrait une option. Nommé par son dossier, il reste un fichier, et la commande refaite porte son adresse entière."""
    for c in ('controle -x.json', 'controle --preuve -x.json', 'controle %s/a.json --preuve -x.json' % B, 'controle "-x.json"', "controle '--preuve'", 'trouver "-x"', 'lancer -x'):
        assert not juge('python outils/wiki.py ' + c, ici), c
    r = juge('python outils/wiki.py controle %s/-x.json' % B, ici)
    assert droits.mots(r)[0][-1][0] == os.path.join(ici, os.path.normpath(B), '-x.json').replace('\\', '/')

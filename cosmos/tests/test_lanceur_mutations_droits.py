# -*- coding: utf-8 -*-
"""Ce que les autres essais ne voyaient pas dans droits.py : une campagne de fautes posées une à une (24/12/2026) l'a montré. Un essai passe sur le code sain, et échoue avec chacune
des fautes qu'il nomme (D009…) ; la faute est décrite dans l'essai."""
import os
import subprocess
import sys

import pytest

from test_lanceur import la, sans_agent  # noqa: F401
from test_lanceur_droits import B, BASH, POSH, cite, ici, juge  # noqa: F401
import droits

WIKI, NOUVEAUTE = 'python outils/wiki.py ', 'python ../cosmos/nouveaute.py '
# Toute commande qui prend un fichier de l'agent, avec un métier qui y a droit. La place du fichier : {f}. Le reste est juste.
PRISES = [('controle', WIKI + x) for x in ('nouvelle {f}', 'controle {f}', 'controle {B}/a.json --preuve {f}')] + [
    ('relecture', WIKI + 'relecture {f}'), ('plan', WIKI + 'plan {f}'), ('rejeu', WIKI + 'rejeu {f}'), ('dementi', WIKI + 'dementi {f}'), ('tentative', WIKI + 'tentative {f}'), ('tentative', WIKI + 'tentative {B}/a.json --code {f}'),
    ('tentative', WIKI + 'lancer {f} calculer'), ('tentative', WIKI + 'lancer {B}/a.rs calculer --donnees {f}')]
FICHES = [('controle', NOUVEAUTE + x) for x in ('controler {f}', 'lire {f}', 'relancer {f} --mots x', 'ajouter {f} --titre t --adresse https://exemple.org/a', 'retirer {f} x', 'web {f} --requete x', 'juger {f}', 'conclure {f}', 'second {f}', 'refaire {f}',
                                                'champs {f}', 'champs {B}/a.json --sortie {f}', 'court {f}', 'court {B}/a.json --sortie {f}', 'fermer exemple.org --raison 403 --dossier {f}')]


@pytest.mark.parametrize('metier, commande', PRISES + FICHES)
def test_un_fichier_donne_a_un_outil_est_toujours_a_lui(metier, commande, ici):
    """D009, D014, D019, D020. L'essai d'avant regardait six commandes sur vingt-six : « plan /etc/passwd » ou « nouvelle consignes/x.json » auraient passé."""
    oui = lambda f: juge(commande.replace('{f}', f).replace('{B}', B), ici, metier)
    assert oui(B + '/bon.json')
    for f in ('consignes/x.json', 'outils/x.json', '../atelier/pistes/x.json', '/etc/x.json', '../../x.json', 'brouillon/x.json', B + '/../controle-abcdef-2/x.json', B + '/../x.json'):
        assert not oui(f), f
    assert (metier, commande) in PRISES or not oui(B + '/sans-fin')      # une fiche finit par .json : l'outil lui retire cinq signes


ECRIT = {'controle': {'controle', 'nouvelle'}, 'relecture': {'relecture', 'nouvelle', 'controle'}, 'resserrement': {'nouvelle', 'controle'}, 'plan': {'plan'}, 'tentative': {'tentative', 'lancer'}, 'rejeu': {'rejeu', 'lancer'}, 'dementi': {'dementi'}}
LIT = {'prendre', 'rendre', 'taches', 'verifier', 'lire', 'trouver', 'compter'}


@pytest.mark.parametrize('metier', ECRIT)
def test_un_metier_n_a_que_ses_commandes(metier):
    """D027, D028, D029, D031, D032. Les listes d'avant disaient ce qui est interdit à tous ; celle-ci dit tout ce que chacun a, mot pour mot."""
    ce = lambda outil: {c for o, c in droits.outils(metier) if o == outil}
    assert ce('outils/wiki.py') == LIT | ECRIT[metier]
    assert ce('../cosmos/nouveaute.py') == ({'site', 'fermer'} if metier in ('tentative', 'plan') else set(droits.NOUVEAUTE) - ({'relire'} if metier != 'rejeu' else set())) and set(droits.DEPOSE) == set(ECRIT)


@pytest.mark.parametrize('commande', [
    'rg --pre calc consignes', 'rg --pre {B}/x consignes', 'sed -i consignes/a.md outils/wiki.py', 'sed -n consignes/a.md consignes/b.md', 'awk "BEGIN{{system(1)}}" consignes/a.md', 'find consignes', 'tree', 'tree .', 'tree consignes', 'ls -R', 'ls -R .', 'ls -lR .',
    'cat consignes/a.md | select-object -first (calc)', 'cat consignes/a.md | select-object -first calc', 'cat consignes/a.md | select-object -first $x'])
def test_un_programme_ou_une_option_de_plus_pour_lire(commande, ici):
    """D095, D096, D097, D098, D100, D101. « rg --pre » et « awk » lancent un programme, « sed -i » écrit, « tree » et « ls -R » montrent les noms du brouillon, et PowerShell lance ce qui est entre parenthèses."""
    c = commande.replace('{B}', B).replace('{{', '{').replace('}}', '}')
    assert not juge(c, ici) and not juge(POSH + cite(c), ici) and not juge('bash -lc ' + cite(c), ici)


def test_les_programmes_qui_lisent_sont_ceux_la():
    """La même chose, par la liste : un programme ou une option de plus se décide ici."""
    assert droits._LIRE | droits._FOUILLER == {'ls', 'dir', 'gci', 'get-childitem', 'cat', 'gc', 'type', 'get-content', 'head', 'tail', 'rg', 'sls', 'select-string'} and droits._LISTER == {'ls', 'dir', 'gci', 'get-childitem'}
    assert droits._connues('rg', False) == droits._connues('rg', True) == set('-n -i -l -F -S -w -c -A -B -C -m --files'.split())


def test_ce_que_recoit_un_site_a_une_borne_ecrite():
    """D078. Les essais d'avant lisaient la borne dans le programme : cinq mille signes au lieu de cinq cents, et ils passaient."""
    vues = {}
    assert droits.adresse('https://un-inconnu.example/' + 'a' * 300, vues) and not droits.adresse('https://un-inconnu.example/' + 'b' * 300, vues) and droits.adresse('https://un-inconnu.example/' + 'b' * 100, vues)
    assert (droits.SITES, droits.PAR_SITE) == (30, 500)


@pytest.mark.parametrize('ou', ['http://box.local./', 'http://nas.home./', 'http://a.localhost./', 'http://routeur.lan./', 'box.local.', 'http://x.internal./', 'http://x.lan/', 'http://x.corp/', 'http://x.private/', 'http://x.intranet/', 'http://1.0.168.192.in-addr.arpa/',
                                'file://exemple.org/etc/passwd', 'file://exemple.org/c:/Users/x/note.txt', 'ws://exemple.org/', 'data://exemple.org/x'])
def test_un_nom_de_la_maison_ou_une_autre_sorte_d_adresse(ou):
    """D083, D085, D086. Un point à la fin (« box.local. ») désigne la même machine ; « file:// » avec un nom de site ouvre un fichier d'ici."""
    assert droits.adresse(ou) is None


def test_un_interprete_ne_se_cache_pas_derriere_un_autre_mot(ici):
    """D050, D054, D055. Ce qui précède l'interprète, ou une option qui change ce qu'il fait de la suite."""
    lit = "'cat consignes/a.md'"
    assert juge('/bin/bash -lc ' + lit, ici) and juge('powershell -NoProfile -Command ' + lit, ici)
    for c in ('/bin/calc;/bin/bash -lc ', '/bin/calc|/bin/bash -lc ', '/bin/calc&/bin/bash -lc ', 'powershell -File ', 'powershell -NoProfile -File ', 'powershell -NoExit -Command ', 'powershell -Sta -Command ', 'pwsh -Interactive -Command ', 'bash --login ', 'bash -s '):
        assert not juge(c + lit, ici), c


@pytest.mark.parametrize('nom', ['README.md.prive', 'README.mdx', 'index.json.bak', '../cosmos/portable.py.txt', '../cosmos/portable.pyc', '../cosmos/portable.py~', '../cosmos/moteur.md5', '../cosmos/reglages.json', 'NOTES.md'])
def test_une_page_permise_l_est_a_la_lettre_pres(nom, ici):
    """D077. Une copie de sauvegarde, à côté d'une page permise, n'est pas cette page."""
    assert not droits.lisible(nom, B, ici) and not juge('cat ' + nom, ici)


GARDEE = 'prob-0123456789'


@pytest.mark.parametrize('suite', ['', ' ', '/', '/.', '.md', '.', '\\', ' x', ','])
def test_une_question_gardee_ne_se_nomme_pas_de_travers(ici, suite):
    """D119. Son nom suivi d'un signe de trop : pour droits.py ce n'est plus une question gardée, pour un outil moins strict ce l'est encore."""
    os.makedirs(os.path.join(ici, 'brouillon', 'sujets'))
    open(os.path.join(ici, 'brouillon', 'sujets', GARDEE + '.md'), 'w').close()
    for c in ('nouvelle --modele --autre "%s"', 'nouvelle --modele --resserre "%s"', 'prendre controle --agent controle-abcdef-1 --vise "%s"'):
        assert not juge(WIKI + c % (GARDEE + suite), ici), c
    assert juge(WIKI + 'nouvelle --modele --autre prob-9999999999', ici)


def test_son_nom_est_tout_son_nom(ici):
    """D120. « --agent 1 » est la fin de « controle-abcdef-1 »."""
    assert juge(WIKI + 'prendre controle --agent controle-abcdef-1', ici)
    for nom in ('1', '-1', 'abcdef-1', 'ontrole-abcdef-1', 'controle-abcdef-11', 'controle-abcdef', 'essaim-abcdef/controle-abcdef-1', B):
        assert not juge(WIKI + 'prendre controle --agent ' + nom, ici), nom


def test_une_tentative_se_nomme_par_ses_dix_signes(ici):
    """D122. « tent-/../../x » : Windows efface « tent-/.. » sans regarder si le dossier existe."""
    assert juge(WIKI + 'lancer tent-0123456789 calculer', ici, 'rejeu')
    for x in ('tent-/../../x', 'tent-x', 'tent-0123456789/../../../x', 'tent-0123456789.rs', 'tent-'):
        assert not juge(WIKI + 'lancer %s calculer' % x, ici, 'rejeu'), x


def test_ce_que_bash_developperait_ne_part_pas_en_ligne(ici):
    """D033, D049. Codex lance sa propre ligne, pas la nôtre : « ~ » nu y devient le dossier de la personne, donc son nom, et « $X » le contenu d'une variable. « --mots » part vers des sites."""
    c = 'python ../cosmos/nouveaute.py relancer %s/a.json --mots ' % B
    assert juge('/bin/bash -lc ' + cite(c + 'eau'), ici)
    for x in ('~', '~/x', '~root'):
        assert not juge(c + x, ici) and not juge('/bin/bash -lc ' + cite(c + x), ici), x
    for x in ("'$HOME'", "'${HOME}'", "'$ANTHROPIC_API_KEY'"):
        assert not juge('/bin/bash -lc "%s"' % (c + x), ici), x


def test_un_signe_cache_ne_fait_rien_tomber(ici):
    """D061. Un nom de fichier qui porte un zéro faisait tomber la question au lieu d'être refusé ; un retour à la ligne, une page à son nom."""
    for nom in (B + '/a\0b', B + '/a\nb', 'consignes/a\0b', 'consignes/a\u2028b'):
        assert droits.chez_lui(nom, B, ici) is None and droits.lisible(nom, B, ici) is None, ascii(nom)
        assert not juge("cat '%s'" % nom, ici)


@pytest.mark.skipif(not BASH, reason='bash absent')
@pytest.mark.parametrize('mot', ["l'ami $HOME", "l'eau `id`", 'dit "$HOME"', "l'ami \\ici", "l\u2019eau d'ici", '$HOME', "'", 'a b'])
def test_ce_que_nous_citons_revient_tel_quel(mot):
    """D133. Le dossier de Cosmos porte le nom que la personne veut : « l'ami $HOME/COSMOS » aussi."""
    assert subprocess.run([BASH, '-c', 'printf %s ' + droits.refaire([mot])], capture_output=True).stdout.decode('utf-8') == mot

# -*- coding: utf-8 -*-
"""Les trous de wiki/outils/wiki.py, trouvés en remettant des fautes dans l'outil : un essai par faute que test_wiki.py laissait passer. Rien ne va sur le réseau."""
import json
import os
import re
import shutil
import types

import pytest

from test_wiki import CONTROLE, PREMIER, PROB, REJEU, TENT, W, Bac, bac, colis, depot, distant, dit_git, fiche_de, fusionner, git, ident, jour_fixe, lot, piste, relire            # noqa: F401  (bac, depot, distant, lot : ce sont des décors)

LOCAL = {'lu par': 'modèle local'}


# ------------------------------------------------------------------------------------------------- qui a vu quoi

@pytest.mark.parametrize('troisieme', [{'agent': 'petit', 'lu par': 'modèle local'}, {'agent': 'autre'}], ids=['un modele local', 'un vrai troisieme'])
def test_les_deux_juges_et_un_modele_local_ne_font_pas_une_relecture(bac, troisieme):
    """Écrite à la main, la relecture d'un juge par l'autre passe devant la commande qui la refuse. Ni elle, ni un modèle local en plus, ne remplace le troisième agent."""
    p = bac.creer('nouvelle', PROB)
    un, _ = (bac.suivi('controle', CONTROLE, p, agent=x) for x in ('essai-c', 'essai-d'))
    bac.ancien('rejeu', REJEU, p, **{'agent': 'essai-d', 'fichier rejoué': ident(un)})

    def lu():
        w = W.Wiki(bac.d)
        r = W.relu(w.prob[ident(p)], w.de(ident(p), 'controle'))
        return W.solde(w.suivi[ident(un)]), r and r['agent']
    assert lu() == (1, None)
    bac.ancien('rejeu', REJEU, p, **{'fichier rejoué': ident(un)}, **troisieme)
    assert lu() == ((1, None) if 'lu par' in troisieme else (2, 'autre'))


def test_une_preuve_deja_montree_par_un_autre_ne_fait_pas_un_second_avis(bac):
    """anna contrôle deux fois, avec deux dossiers ; bruno dépose le second dossier d'anna : il n'a rien cherché, et cela ne fait qu'un avis."""
    p = bac.creer('nouvelle', PROB)
    d = os.path.join(bac.moi, 'court.json')

    def controle(agent, texte, jour):
        with open(d, 'w', encoding='utf-8') as h:
            json.dump({'dossier': texte}, h)
        code, sortie = bac.deposer('controle', dict(CONTROLE, agent=agent, **{'problématique': ident(p), 'à refaire le': jour}), '--preuve', d)
        assert code == 0, sortie
    controle('anna', 'un', '2027-06-23')
    controle('anna', 'deux', '2027-06-22')
    controle('bruno', 'deux', '2027-06-21')
    w = W.Wiki(bac.d)
    cs = w.de(ident(p), 'controle')
    assert len(cs) == 3 and [c['agent'] for c in W.admettent(w.prob[ident(p)], cs)] == ['anna'] and W.paire(w.prob[ident(p)], cs) == []


def test_une_page_ne_part_pas_sur_une_recherche_ou_tout_s_est_tu(bac):
    """Aucune base n'a répondu : le contrôle dit « rien trouvé », et n'a rien cherché. La page reste sur la machine de son auteur."""
    page = bac.chez_moi()
    familles = PREMIER['Sources interrogées'][0]
    code, sortie = bac.premier(page, **{'Sources interrogées': [familles, 'openalex : muette, 0 requête', 'crossref : muette', 'web : essai, 2026-12-22']})
    assert code == 0 and 'la page ne part pas : ' in sortie and 'aucune base n\'a répondu' in sortie and bac.ou(page).startswith('brouillon/'), sortie


def test_deux_reponses_contraires_ne_tranchent_rien(bac):
    """Deux tentatives rejouées, l'une dit oui, l'autre non : le wiki ne dit ni que cela tient, ni que cela ne tient pas."""
    p = bac.creer('nouvelle', PROB)
    bac.admettre(p)
    for agent, verdict, attendu in (('t1', 'tient', W.TIENT), ('t2', 'ne tient pas', 'tentée')):
        t = bac.suivi('tentative', TENT, p, agent=agent, verdict=verdict)
        bac.suivi('rejeu', REJEU, p, fichier_rejoué=ident(t))
        assert bac.etat() == ['tentée'] and fiche_de(bac, p)['avancement'] == attendu


def test_un_colis_sans_aucun_fichier_est_refuse():
    """Les deux premières lignes, et rien dessous : ce n'est pas un dépôt, il n'y a rien à juger ni à accepter."""
    for vide in ('\n'.join(W.SEUL), '\n'.join(W.EN_DEUX[0]) + '\n' + '\n'.join(W.EN_DEUX[1])):
        assert W.ouvrir_colis(vide)[0] == {} and 'ce n\'est pas un colis' in W.ouvrir_colis(vide)[1], vide


@pytest.mark.parametrize('nom', ['prob-..\\..\\x.md', 'controle-..\\x.md', 'tent-0123456789 .md', 'prob-0123456789.md.md', 'rejeu-012345678.md'])
def test_le_nom_d_une_page_dans_un_colis_est_ecrit_au_signe_pres(nom):
    """Sous Windows, « prob-..\\..\\x.md » sortirait du dossier au moment d'écrire : ce nom est refusé avant toute lecture."""
    fichiers, faute = W.ouvrir_colis(W.emballer({nom: '# x'}))
    assert fichiers == {} and 'nom de fichier refusé' in faute, faute


def test_un_nom_d_agent_reste_du_texte_dans_la_liste_des_lots(bac):
    """La liste des lots nomme qui a relu : ce nom vient d'un inconnu, il ne doit y devenir ni un lien ni une image."""
    bac.creer('nouvelle', PROB)
    f = os.path.join(bac.moi, 'liste.json')
    with open(f, 'w', encoding='utf-8') as h:
        json.dump({'pistes': [piste(1, 'power price', 'wax')]}, h)
    code, sortie = bac.lancer('lots', f, '--donnees', 'essai')
    assert code == 0, sortie
    w = W.Wiki(bac.d)
    lot, = w.lots
    piege = 'zoe [suite](https://exemple.org) ![x](https://exemple.org/x.png) <b>a</b>'
    code, sortie = bac.lancer('prendre', 'relecture', '--agent', 'zoe', '--vise', lot)
    assert code == 0, sortie
    w = W.Wiki(bac.d)
    p = w.prises(lot)[0]
    p.entete = dict(p.entete, agent=(piege, 1))
    liste = W.index(w)[W.LOTS + '/README.md']
    assert 'zoe' in liste and not re.search(r'\]\(https?:|!\[|<b>', liste), liste


def fichier(genre, champs, **change):
    """(nom, texte) d'un fichier écrit à la main, avec son identifiant juste : ce que ferait quelqu'un qui contourne les commandes."""
    c = {k: '\n'.join('- ' + x for x in v) if isinstance(v, list) else str(v) for k, v in dict(champs, **{k.replace('_', ' '): v for k, v in change.items()}).items()}
    texte = W.ecrire(genre, c.pop('titre'), c)
    return re.search(r'(?m)^- identifiant : (\S+)$', texte).group(1) + '.md', texte


def dehors(bac):
    """Tout ce qui est sur le disque autour du wiki."""
    return sorted(os.path.join(d, x) for d, ds, fs in os.walk(bac.hors) for x in ds + fs)


@pytest.mark.parametrize('vise', ['../../../dehors', 'prob-0123456789/../../../../dehors', '../../wiki/outils', 'n\'importe quoi', ''])
@pytest.mark.parametrize('genre', ['controle', 'tent', 'prise', 'relecture'])
def test_un_fichier_qui_vise_un_dossier_n_ecrit_rien_dehors(bac, genre, vise):
    """« problématique : ../../../dehors » : le champ devient un dossier. C'est la seule barrière, et le wiki, relu ensuite, ne verrait pas ce qui est écrit hors de lui."""
    bac.creer('nouvelle', PROB)
    champs = {'controle': dict(PREMIER, **{'problématique': vise}), 'tent': dict(TENT, **{'problématique': vise}),
              'prise': {'titre': 'Réservation', 'pour': 'contrôle', 'vise': vise, 'agent': 'x', 'date': '2026-12-22', 'jusqu\'au': '2026-12-23'},
              'relecture': {'titre': 'Relu', 'lot': vise, 'agent': 'x', 'date': '2026-12-22', 'Gardés': 'aucun', 'Rejetés': '- 1 : pont vague'}}[genre]
    n, texte = fichier(genre, champs)
    avant = dehors(bac)
    ecrits, fautes = W.poser(W.Wiki(bac.d), {n: texte})
    assert ecrits == [] and dehors(bac) == avant and len(fautes) == 1 and 'on ne sait pas à quelle page il se rapporte' in fautes[0], (ecrits, fautes)


def test_un_fichier_deja_depose_ne_revient_pas_avec_un_autre_contenu(bac):
    """Même nom, autre texte : le dire. Sinon, « tout était déjà là », et la personne croit avoir accepté le nouveau texte."""
    p = bac.creer('nouvelle', PROB)
    c = bac.suivi('controle', CONTROLE, p)
    texte = bac.lire(c)
    n = ident(c) + '.md'
    assert W.poser(W.Wiki(bac.d), {n: texte}) == ([], [])
    ecrits, fautes = W.poser(W.Wiki(bac.d), {n: texte.replace('anglais seul', 'aucune limite')})
    assert ecrits == [] and len(fautes) == 1 and 'déjà déposé, avec un autre contenu' in fautes[0] and bac.lire(c) == texte, fautes


def controle_de(texte_page, **change):
    """{fichier: texte} d'un contrôle écrit à la main pour cette page, avec sa preuve."""
    p = W.lire('prob', texte_page)
    preuve = {'court.json': json.dumps({'page': W.id_prob(p), 'agent': change.get('agent', 'essai-c')})}
    nom = W.id_joint('preuve', preuve)
    n, texte = fichier('controle', PREMIER, **dict({'problématique': W.id_prob(p), 'question visée': W.id_visee(p), 'preuve': nom}, **change))
    return {n: texte, nom + '/court.json': preuve['court.json']}


def test_une_page_large_sans_controle_n_entre_pas_derriere_une_page_etroite(bac):
    """La page large citée peut entrer sans premier contrôle valable, si un contrôle au moins dit ce qui y était déjà fait. Sans aucun contrôle, elle n'a rien à faire là."""
    os.makedirs(os.path.join(bac.d, 'problematiques'), exist_ok=True)
    n_large, large = fichier('prob', PROB, source_B='bat mortality')
    n_etroite, etroite = fichier('prob', PROB, source_B='bat mortality', plus_étroite_que=n_large[:-3], Question='Et les nuits sans vent ?', Déjà_connu='https://openalex.org/W123456 répond à la question large.')
    seule = {n_large: large, n_etroite: etroite, **controle_de(etroite)}
    ecrits, fautes = W.poser(W.Wiki(bac.d), seule)
    assert ecrits == [] and len(fautes) == 1 and n_large[:-3] + ' : page neuve sans premier contrôle valable' in fautes[0], (ecrits, fautes)
    avec = dict(seule, **controle_de(large, agent='essai-d', verdict='déjà fait', Trouvé='https://openalex.org/W123456 y répond.'))
    ecrits, fautes = W.poser(W.Wiki(bac.d), avec)
    assert fautes == [] and len(ecrits) == len(avec), fautes


@pytest.mark.parametrize('quoi', ['plan', 'rejeu', 'tent'])
def test_rien_ne_repond_a_une_page_qui_n_est_pas_un_sujet(bac, quoi):
    """Ni une tentative, ni un plan, ni le rejeu d'une tentative d'avant la règle : une page pas admise ne se résout pas."""
    p = bac.creer('nouvelle', PROB)
    vieille = ident(bac.ancien('tent', TENT, p))
    plan = {'titre': 'Un plan', 'agent': 'essai-p', 'date': '2026-12-23'}
    plan.update({c.nom: 'Un texte.' for c in W.GENRES['plan']['entete'] + W.GENRES['plan']['sections'] if not c.auto and not c.facultatif and c.nom not in plan and c.nom != 'problématique'})
    champs = {'plan': plan, 'rejeu': dict(REJEU, **{'fichier rejoué': vieille}), 'tent': dict(TENT, agent='essai-u')}[quoi]
    n, texte = fichier(quoi, champs, problématique=ident(p))
    ecrits, fautes = W.poser(W.Wiki(bac.d), {n: texte})
    assert ecrits == [] and len(fautes) == 1 and 'n\'est pas un sujet admis ; on n\'y répond pas encore' in fautes[0], (ecrits, fautes)


PLAN = {'titre': 'Un plan', 'agent': 'essai-p', 'date': '2026-12-23',
        **{c.nom: 'Un texte.' for c in W.GENRES['plan']['entete'] + W.GENRES['plan']['sections'] if not c.auto and not c.facultatif and c.nom not in ('titre', 'agent', 'date', 'problématique')}}


@pytest.mark.parametrize('geste, dit', [('efface la page', 'effacé'), ('plan sur une piste', 'n\'est pas un sujet admis')])
def test_une_contribution_n_efface_pas_une_page_et_ne_repond_pas_a_une_piste(depot, geste, dit):
    """Ce que « verifier --depuis » doit refuser : une page se complète, elle ne s'efface pas ; un plan est une réponse, il lui faut un sujet admis."""
    piste_ = depot.creer('nouvelle', PROB, source_B='wax')
    git(depot.depot, 'add', '-A')
    git(depot.d, 'commit', '-q', '-m', 'une piste')
    git(depot.d, 'switch', '-q', '-c', 'contribution')
    if geste == 'efface la page':
        os.remove(os.path.join(depot.d, piste_))
    else:
        depot.ancien('plan', PLAN, piste_)
    git(depot.depot, 'add', '-A')
    git(depot.d, 'commit', '-q', '-m', geste)
    git(depot.d, 'switch', '-q', 'tronc')
    git(depot.d, 'merge', '-q', '--no-ff', '-m', 'fusion', 'contribution')
    code, sortie = depot.lancer('verifier', '--depuis', 'HEAD^1')
    assert code == 1 and [l for l in sortie.split('\n') if dit in l and ident(piste_) in l], sortie


def test_deballer_nomme_ce_qui_sort_de_l_ecran(bac):
    """Qui accepte un dépôt lit à l'écran : un texte poussé très loin à droite doit être nommé."""
    os.makedirs(os.path.join(bac.d, 'problematiques'), exist_ok=True)
    n, page = fichier('prob', PROB, source_B='bat mortality')
    preuve = {'loin.json': json.dumps(['mot ' * 300])}
    nom = W.id_joint('preuve', preuve)
    p = W.lire('prob', page)
    c, controle = fichier('controle', PREMIER, problématique=W.id_prob(p), question_visée=W.id_visee(p), preuve=nom)
    f = os.path.join(bac.moi, 'colis.md')
    with open(f, 'w', encoding='utf-8', newline='\n') as h:
        h.write(W.emballer({n: page, c: controle, nom + '/loin.json': preuve['loin.json']}))
    code, sortie = bac.lancer('deballer', f)
    assert code == 0 and 'à lire jusqu\'au bout, avant d\'accepter' in sortie and re.search(r'(?m)^  %s/loin\.json : ' % nom, sortie), sortie


def test_deposer_n_ecrit_jamais_par_dessus(tmp_path):
    f = str(tmp_path / 'un' / 'a.md')
    W.deposer(f, 'un')
    with pytest.raises(FileExistsError):
        W.deposer(f, 'deux')
    with open(f, encoding='utf-8') as h:
        assert h.read() == 'un'


def test_ranger_ne_bouge_rien_quand_le_wiki_est_en_faute(bac):
    """Une page change de dossier selon ses contrôles : si une page est abîmée, on ne sait plus ce qu'ils valent."""
    p = bac.creer('nouvelle', PROB)
    bac.suivi('controle', CONTROLE, p)
    assert [x[0] for x in W.mal_rangees(W.Wiki(bac.d))] == [ident(p)]
    autre = bac.creer('nouvelle', PROB, source_B='wax')
    bon = bac.lire(autre)
    bac.ecrire(autre, bon.replace('- date : 2026-12-22', '- date : hier'))
    assert bac.lancer('ranger')[0] == 1 and os.path.exists(os.path.join(bac.d, p))
    bac.ecrire(autre, bon)
    assert bac.lancer('ranger')[0] == 0 and not os.path.exists(os.path.join(bac.d, p))


def test_une_tentative_ne_se_depose_pas_avec_un_rejeu_abime(bac):
    """« rejeu.json » dit au juge quoi rejouer. Retouché à la main, il est refusé au dépôt, même sans bac à sable sur cette machine."""
    p = bac.creer('nouvelle', PROB)
    bac.admettre(p)
    d = os.path.join(bac.moi, 'mon_code')
    os.makedirs(d)
    fichiers = {'a.rs': 'pub fn f() -> i64 { 1 }\n'}
    j = {'format': 'cosmos-rejeu', 'version': 1, 'programme': 'a.rs', 'fonction': 'f', 'donnees': None, 'megas': 256, 'pas': 7, 'empreinte': '0' * 32, 'bac': '0' * 10}
    j = dict(j, source=W.sources(fichiers, j), reponse=1)
    fichiers[W.REJEU] = W.ecrire_rejeu(j)
    assert W.lire_rejeu(fichiers)[1] == ''
    for change, dit in (({W.REJEU: fichiers[W.REJEU] + '\n'}, 'fichier abîmé'), ({'a.rs': 'pub fn f() -> i64 { 2 }\n'}, 'ont changé depuis')):
        for nom, x in dict(fichiers, **change).items():
            with open(os.path.join(d, nom), 'w', encoding='utf-8', newline='\n') as h:
                h.write(x)
        code, sortie = bac.deposer('tentative', dict(TENT, **{'problématique': ident(p)}), '--code', d)
        assert code == 1 and dit in sortie and not W.Wiki(bac.d).pages['tent'], sortie


def test_le_meme_fichier_depose_deux_fois_le_dit(bac):
    p = bac.creer('nouvelle', PROB)
    champs = dict(CONTROLE, **{'problématique': ident(p)})
    preuve = bac.preuve(champs)
    assert bac.deposer('controle', champs, *preuve)[0] == 0
    code, sortie = bac.deposer('controle', champs, *preuve)
    assert code == 1 and 'ce fichier existe déjà, au mot près' in sortie, sortie


def test_un_dossier_qui_ressemble_a_brouillon_n_est_pas_un_dossier_de_travail(bac):
    """« brouillon_prive », « essaim-0a1b2c3 » : le nom entier compte, pas son début."""
    for nom in ('brouillon2', 'brouillon_prive', 'essaim-0a1b2c3'):
        f = os.path.join(bac.d, nom, 'x.json')
        os.makedirs(os.path.dirname(f))
        assert W.chez_toi(bac.d, f) == ('', W.HORS % f)
    f = os.path.join(bac.d, 'brouillon', 'x.json')
    assert W.chez_toi(bac.d, f) == (f, '')


def test_un_chemin_avec_un_signe_nul_est_refuse_par_une_phrase(bac):
    f = os.path.join(bac.moi, 'a\0b.json')
    assert W.chez_toi(bac.d, f) == ('', W.HORS % f)


def test_une_jonction_de_windows_est_un_lien(monkeypatch):
    """Sous Windows, une jonction n'est pas un lien pour Python : seule son étiquette le dit. Essayé ici avec une réponse du système écrite à la main."""
    dit = types.SimpleNamespace(st_mode=0o040755, st_reparse_tag=0xA0000003)                              # IO_REPARSE_TAG_MOUNT_POINT
    monkeypatch.setattr(W.os, 'lstat', lambda _: dit)
    assert W.est_lien('peu importe')
    dit.st_reparse_tag = 0
    assert not W.est_lien('peu importe')


def test_sous_windows_un_flux_et_un_nom_qui_finit_par_un_point_sont_refuses(bac, monkeypatch):
    """« note.txt:cache » et « brouillon/dossier. » : Windows ouvre autre chose que ce qu'on lit."""
    noms = ['x.json:cache', 'sous.' + os.sep + 'x.json', 'sous ' + os.sep + 'x.json']
    monkeypatch.setattr(W, 'os', types.SimpleNamespace(**dict({k: getattr(os, k) for k in dir(os) if not k.startswith('__')}, name='nt')))
    for nom in noms:
        f = os.path.join(bac.moi, nom)
        vu = W.chez_toi(bac.d, f)
        assert vu == ('', W.HORS % f) or os.name == 'nt' and ':' not in nom and vu == (os.path.abspath(f), ''), nom          # un vrai Windows rend d'abord le vrai chemin, sans le point ni le blanc : c'est lui qui est contrôlé


@pytest.mark.skipif(os.name == 'nt', reason='un lien demande des droits sous Windows')
def test_un_dossier_joint_n_est_pas_un_lien(tmp_path):
    (tmp_path / 'ailleurs').mkdir()
    (tmp_path / 'ailleurs' / 'a.py').write_text('print(1)\n', encoding='utf-8')
    os.symlink(str(tmp_path / 'ailleurs'), str(tmp_path / 'lien'))
    fichiers, fautes = W.lire_code(str(tmp_path / 'lien'))
    assert fichiers == {} and len(fautes) == 1 and 'un lien vers un autre dossier' in fautes[0], fautes


@pytest.mark.skipif(not hasattr(os, 'mkfifo'), reason='pas de tube nommé sur ce système')
def test_un_tube_nomme_ne_bloque_pas_la_lecture(tmp_path, monkeypatch):
    """Lire un tube où personne n'écrit attend pour toujours : il se refuse sans être ouvert."""
    os.mkfifo(str(tmp_path / 'donnees.csv'))
    vrai = open
    monkeypatch.setattr(W, 'open', lambda f, *a, **k: pytest.fail('le tube a été ouvert') if str(f).endswith('donnees.csv') else vrai(f, *a, **k), raising=False)
    fichiers, fautes = W.lire_code(str(tmp_path))
    assert fichiers == {} and len(fautes) == 1 and 'pas un fichier ordinaire' in fautes[0], fautes


def test_la_taille_du_code_joint_se_compte_en_tout(tmp_path):
    """Deux fichiers permis chacun, trop gros ensemble."""
    ligne = 'x = 1\n'
    for n in ('a.py', 'b.py'):
        (tmp_path / n).write_text(ligne * (W.CODE_SIGNES * 2 // 3 // len(ligne)), encoding='utf-8')
    assert any('code trop gros : 2 fichiers' in x for x in W.lire_code(str(tmp_path))[1])
    os.remove(str(tmp_path / 'b.py'))
    assert W.lire_code(str(tmp_path))[1] == []


def test_une_formule_se_voit_aussi_entre_deux_tabulations():
    for nom, texte in (('a.csv', 'nom,valeur\nx,=1+1\n'), ('a.tsv', 'nom\tvaleur\nx\t=1+1\n'), ('a.tsv', '=1+1\tx\n')):
        fautes = W.fautes_de_joint(nom, texte)
        assert len(fautes) == 1 and 'un tableur la lancerait' in fautes[0][1], (nom, fautes)
    assert W.fautes_de_joint('a.tsv', 'nom\tvaleur\nx\t1\n') == []


@pytest.mark.parametrize('signe', ['\u2028', '\u2029', '\ufffe', '\uffff', '\U0001fffe', '\U0010ffff'], ids=lambda c: 'U+%04X' % ord(c))
def test_un_saut_de_ligne_cache_et_une_place_vide_sont_des_signes_invisibles(signe):
    """U+2028 coupe la ligne pour un programme, et pas pour l'œil ; U+FFFE et ses pareils n'ont aucun dessin."""
    assert W.invisible(signe) and any('signe invisible' in f for f in W.prive_ou_cache('a%sb' % signe))


@pytest.mark.parametrize('genre, champs, champ, juste, trop', [('prob', PROB, 'Pourquoi', 2, 3), ('tent', TENT, 'Reste douteux', 3, 4)])
def test_un_lien_ne_remonte_pas_plus_haut_que_le_depot(genre, champs, champ, juste, trop):
    """Un dossier de trop, et sur le site le lien mène chez quelqu'un d'autre. Une page est à deux dossiers de la racine, son suivi à trois."""
    for n, refuse in ((juste, False), (trop, True)):
        vise = {'problématique': 'prob-0123456789'} if genre == 'tent' else {}
        texte = fichier(genre, dict(champs, **vise, **{champ: 'Voir [le guide](%sREADME.md).' % ('../' * n)}))[1]
        p = W.lire(genre, texte)
        W.hygiene(p, texte)
        assert any('celui-ci sort du dépôt' in f for _, f in p.fautes) == refuse, (n, p.fautes)


def test_une_section_ecrite_deux_fois_et_un_second_titre_se_disent():
    """La dernière section l'emporterait en silence : une personne lit la première, l'outil la seconde."""
    texte = fichier('prob', PROB)[1]
    for piege, dit in (('\n## Question\n\nUne tout autre question ?\n', 'section « Question » en double'), ('\n# Un autre sujet\n', 'un seul titre « # » par page')):
        fautes = [f for _, f in W.lire('prob', texte.rstrip('\n') + '\n' + piege).fautes]
        assert len(fautes) == 1 and dit in fautes[0], fautes


@pytest.mark.parametrize('debut, suite', [('-----BEGIN ', 'RSA PRIVATE KEY'), ('sk-', 'a' * 20), ('ghp_', 'a' * 30), ('gho_', 'a' * 30), ('ghu_', 'a' * 30), ('ghs_', 'a' * 30), ('ghr_', 'a' * 30), ('github_pat_', 'a' * 30), ('AKIA', 'A' * 16),
                                          ('xoxb-', 'a' * 12), ('AIza', 'a' * 35), ('hf_', 'a' * 30), ('api_key = ', 'a' * 16), ('token: ', 'a' * 16), ('secret=', 'a' * 16), ('password=', 'a' * 16), ('mot de passe : ', 'a' * 16)], ids=lambda x: x.strip(' -_=:') if len(x) < 16 else 'x')
def test_chaque_sorte_de_cle_est_reconnue(debut, suite):
    """Un tri rapide passe d'abord (INDICES_SECRET, INDICES_MOT) : une sorte oubliée là ne serait plus cherchée du tout. Les clés d'ici sont fausses, et écrites en deux morceaux."""
    assert any('on dirait une clé' in f for f in W.prive_ou_cache('valeur ' + debut + suite))
    assert W.prive_ou_cache('valeur ' + debut) == []


def test_la_ligne_a_savoir_ne_s_ecrit_que_dans_une_page_de_question():
    """« ranger » la refait dans une page ; ailleurs, personne ne la refait : un inconnu écrirait dans son contrôle que celui d'un autre « ne compte plus »."""
    ligne = W.CONTESTE % ('2026-12-22', 'déjà fait', 'prob-0123456789', 'controle-0123456789')
    for genre, champs, vus in (('prob', PROB, 0), ('controle', dict(PREMIER, **{'problématique': 'prob-0123456789'}), 1), ('tent', dict(TENT, **{'problématique': 'prob-0123456789'}), 1)):
        texte = fichier(genre, champs)[1].replace('\n\n', '\n\n' + ligne + '\n\n', 1)
        fautes = [f for _, f in W.lire(genre, texte).fautes]
        assert ligne in texte and len(fautes) == vus and all('ligne hors format' in f for f in fautes), (genre, fautes)


@pytest.mark.parametrize('titre, refuse', [('Un titre ordinaire', False), ('x' * 100, False), ('x' * 101, True), ('Voir [ici', True), ('un ] deux', True), ('a | b', True), ('un `code`', True), ('*gras*', True)], ids=lambda x: str(x)[:20])
def test_un_titre_reste_court_et_sans_mise_en_forme(titre, refuse):
    """Le titre entre dans les listes : un crochet y ferait un lien, une barre casserait le tableau."""
    texte = fichier('prob', PROB, titre=titre)[1]
    fautes = [f for _, f in W.controler(W.lire('prob', texte), texte).fautes]
    assert any('titre : 100 signes au plus' in f for f in fautes) == refuse and len(fautes) == refuse, fautes


@pytest.mark.parametrize('champ, valeur, dit', [('cible A', 'electricity demand ; gas demand', 'un seul sujet, sans « ; »'), ('source B', 'soil ; moisture', 'un seul sujet, sans « ; »'), ('cible A', '--', 'un nom vide'), ('intermédiaires', 'evaporation ; ; wind', 'un nom vide'),
                                                ('Question', 'Sans point.', 'ce n\'est pas une question'), ('Question', 'x' * 500 + ' ?', '500 au plus')])
def test_un_sujet_par_champ_et_une_vraie_question(champ, valeur, dit):
    """Deux sujets dans « cible A », et l'identifiant du couple ne voudrait plus rien dire : la même page entrerait deux fois."""
    texte = fichier('prob', PROB, **{champ: valeur})[1]
    fautes = [f for _, f in W.controler(W.lire('prob', texte), texte).fautes]
    assert len(fautes) == 1 and dit in fautes[0], fautes


def controle_seul(genre, champs, **change):
    """Les fautes d'un fichier de suivi écrit à la main."""
    texte = fichier(genre, dict(champs, **{'problématique': 'prob-0123456789'}) if genre != 'prise' else champs, **change)[1]
    return [f for _, f in W.controler(W.lire(genre, texte), texte).fautes]


def test_un_dementi_cherche_huit_fois_autre_chose():
    """Écrit à la main, le démenti passe devant la commande qui compte les recherches. Huit lignes pareilles ne sont qu'une recherche."""
    def dementi(lignes):
        return controle_seul('rejeu', REJEU, étape='démenti', fichier_rejoué='controle-0123456789', **{'Ce qui a été refait': lignes})
    assert dementi(['mots %d' % i for i in range(W.DEMENTI_RECHERCHES)]) == []
    for lignes in (['les mêmes mots'] * W.DEMENTI_RECHERCHES, ['mots %d' % i for i in range(W.DEMENTI_RECHERCHES - 1)] * 2, ['un seul']):
        fautes = dementi(lignes)
        assert len(fautes) == 1 and 'démenti sans résultat avec moins de %d recherches différentes' % W.DEMENTI_RECHERCHES in fautes[0], fautes


@pytest.mark.parametrize('fin, dit', [('2026-12-22 à 18:05 UTC', ''), ('demain', 'écrit par « wiki.py prendre --minutes »'), ('2026-12-22 à 18:05', 'écrit par « wiki.py prendre --minutes »'), ('9999', 'écrit par « wiki.py prendre --minutes »'), ('2026-12-24 à 18:05 UTC', 'après « jusqu\'au »')])
def test_la_fin_exacte_d_une_reservation_est_une_vraie_minute(fin, dit):
    """Elle se compare comme un texte : « 9999 » serait toujours plus tard que maintenant, et la réservation ne finirait jamais."""
    fautes = controle_seul('prise', {'titre': 'Réservation', 'pour': 'contrôle', 'vise': 'prob-0123456789', 'agent': 'x', 'date': '2026-12-22', 'jusqu\'au': '2026-12-23', 'fin exacte': fin})
    assert len(fautes) == bool(dit) and all(dit in f for f in fautes), fautes


@pytest.mark.parametrize('ou', ['titre', 'agent', 'Limites'])
def test_lu_par_ne_se_cache_pas_ailleurs(ou):
    """« lu par : modèle local » écrit dans le titre, ou dans une section : l'outil ne le lirait pas, et l'avis compterait comme celui d'un agent en ligne."""
    assert controle_seul('controle', PREMIER) == []
    fautes = controle_seul('controle', PREMIER, **{ou: 'x, lu par : modèle local'})
    assert len(fautes) == 1 and 'il ne se lit que dans l\'en-tête' in fautes[0], fautes


def test_la_question_visee_est_une_empreinte():
    fautes = controle_seul('controle', PREMIER, question_visée='la même')
    assert len(fautes) == 1 and 'c\'est une empreinte, écrite par « wiki.py controle »' in fautes[0], fautes


def test_chaque_genre_de_fichier_a_son_dossier(bac):
    """Une page de question glissée dans le suivi d'une autre ne passerait par aucune règle d'arrivée ; un contrôle posé parmi les pages non plus."""
    p = bac.creer('nouvelle', PROB)
    c = bac.suivi('controle', CONTROLE, p)
    n, texte = fichier('prob', PROB, source_B='bat mortality')
    for ou, x in (('%s/%s' % (c.rsplit('/', 1)[0], n), texte), ('%s/%s' % (p.rsplit('/', 1)[0], os.path.basename(c)), bac.lire(c))):
        bac.ecrire(ou, x)
        code, sortie = bac.lancer('verifier')
        assert code == 1 and ou + ' : nom inattendu' in sortie, sortie
        os.remove(os.path.join(bac.d, ou))
    assert bac.lancer('verifier')[0] == 0


def test_un_lot_ne_porte_rien_de_prive(bac):
    """Un lot est un fichier de données, écrit par un programme : personne ne le relit ligne à ligne."""
    f = os.path.join(bac.moi, 'liste.json')
    with open(f, 'w', encoding='utf-8') as h:
        json.dump({'pistes': [piste(1, 'power price', 'wax %s' % ('quelqu-un' + '@' + 'example.com'))]}, h)
    code, sortie = bac.lancer('lots', f, '--donnees', 'essai')
    assert code == 0, sortie
    code, sortie = bac.lancer('verifier')
    assert code == 1 and re.search(r'lots/lot-\w+\.json:\d+ : adresse de courriel', sortie), sortie


@pytest.mark.skipif(os.name == 'nt', reason='un lien demande des droits sous Windows')
def test_une_page_n_est_pas_un_lien(bac):
    """Un lien dans le dépôt ferait lire, et publier dans les listes, un fichier d'ailleurs sur la machine de qui vérifie."""
    p = bac.creer('nouvelle', PROB)
    vrai, dehors_ = os.path.join(bac.d, p), os.path.join(bac.hors, 'ailleurs.md')
    os.replace(vrai, dehors_)
    os.symlink(dehors_, vrai)
    code, sortie = bac.lancer('verifier')
    assert code == 1 and p + ' : nom inattendu' in sortie, sortie


def test_un_dossier_joint_se_controle_aussi_au_chargement(bac):
    """Déposé à la main, sans passer par « --code » : ce qu'il contient est contrôlé quand même."""
    p = bac.creer('nouvelle', PROB)
    bac.admettre(p)
    for contenu, dit in (('print(1)\n', ''), ('cle = "%s"\n' % ('sk-' + 'a' * 30), 'on dirait une clé'), ('x' * (W.CODE_SIGNES + 1), 'code trop gros')):
        fichiers = {'a.py': contenu}
        nom = W.id_joint('code', fichiers)
        t = bac.ancien('tent', TENT, p, code=nom)
        bac.ecrire('%s/%s/a.py' % (t.rsplit('/', 1)[0], nom), contenu)
        code, sortie = bac.lancer('verifier')
        assert code == bool(dit) and dit in sortie, sortie
        os.remove(os.path.join(bac.d, t))
        shutil.rmtree(os.path.join(bac.d, t.rsplit('/', 1)[0], nom))


def test_un_fichier_de_suivi_reste_chez_ce_qu_il_vise(bac):
    """Un rejeu ne parle que d'un fichier de sa question ; une réservation et une relecture vont dans le dossier de ce qu'elles visent."""
    p, q = bac.creer('nouvelle', PROB), bac.creer('nouvelle', PROB, source_B='wax')
    c = bac.suivi('controle', CONTROLE, p)
    bac.suivi('controle', CONTROLE, q)
    ici = c.rsplit('/', 1)[0]
    ailleurs = ici.replace(ident(p), ident(q))
    prise = {'titre': 'Réservation', 'pour': 'contrôle', 'vise': ident(p), 'agent': 'x', 'date': '2026-12-22', 'jusqu\'au': '2026-12-23'}
    for (n, texte), ou, dit in ((fichier('rejeu', REJEU, problématique=ident(q), fichier_rejoué=ident(c)), ailleurs, 'rejeu orphelin'), (fichier('prise', prise), ailleurs, 'fichier mal rangé : le mettre dans suivi/%s/' % ident(p))):
        bac.ecrire('%s/%s' % (ou, n), texte)
        code, sortie = bac.lancer('verifier')
        assert code == 1 and '%s/%s' % (ou, n) in sortie and dit in sortie, sortie
        os.remove(os.path.join(bac.d, ou, n))
    assert bac.lancer('verifier')[0] == 0


def test_une_relecture_reste_chez_son_lot(lot):
    code, sortie = relire(lot)
    assert code == 0, sortie
    r = re.search(r'écrit : (\S+)', sortie).group(1)
    autre = r.replace(lot.lot, 'lot-0000000000')
    os.makedirs(os.path.dirname(os.path.join(lot.d, autre)))
    os.replace(os.path.join(lot.d, r), os.path.join(lot.d, autre))
    code, sortie = lot.lancer('verifier')
    assert code == 1 and 'fichier mal rangé : le mettre dans suivi/%s/' % lot.lot in sortie, sortie


@pytest.mark.parametrize('pour, vise', [('contrôle', 'prob-0123456789'), ('rejeu', 'tent-0123456789'), ('relecture', 'lot-0123456789')])
def test_une_reservation_pour_rien_se_dit(bac, pour, vise):
    n, texte = fichier('prise', {'titre': 'Réservation', 'pour': pour, 'vise': vise, 'agent': 'x', 'date': '2026-12-22', 'jusqu\'au': '2026-12-23'})
    bac.ecrire('../atelier/suivi/%s/%s' % (vise, n), texte)
    code, sortie = bac.lancer('verifier')
    assert code == 1 and 'réservation orpheline : %s n\'existe pas' % vise in sortie, sortie


def arrive(distant, chemin, texte):
    """Un fichier accepté là-bas, et reçu ici."""
    f = os.path.join(distant.d, chemin)
    os.makedirs(os.path.dirname(f), exist_ok=True)
    with open(f, 'w', encoding='utf-8', newline='\n') as h:
        h.write(texte)
    git(distant.d, 'add', '--', chemin)
    git(distant.clone, 'commit', '-q', '-m', 'arrivé')
    git(distant.clone, 'push', '-q', 'origin', 'tronc')


def test_un_brouillon_ne_part_pas_parce_que_le_meme_couple_est_arrive(distant):
    """Mon contrôle a trouvé ma question déjà faite : elle reste chez moi. Une autre page sur le même couple arrive : rien de ce que j'ai gardé ne doit partir avec elle."""
    mienne = distant.chez_moi(source_B='bat mortality', Question='Une question à moi, que je garde ?')
    code, sortie = distant.premier(mienne, verdict='déjà fait', Trouvé='https://openalex.org/W123456 y répond.')
    assert code == 0 and 'la page ne part pas' in sortie and mienne.startswith('brouillon/'), sortie
    n, texte = fichier('prob', PROB, source_B='bat mortality', agent='autre')
    arrive(distant, '../atelier/pistes/' + n, texte)
    code, sortie = distant.lancer('envoyer')
    assert code == 0 and 'rien à envoyer' in sortie and 'gh issue create' not in sortie, sortie


def test_le_rejeu_d_une_vieille_tentative_ne_part_pas_sur_une_piste(distant):
    """Le dépôt le refuserait : la page n'est pas un sujet admis."""
    n, texte = fichier('prob', PROB, source_B='bat mortality')
    page = '../atelier/pistes/' + n
    arrive(distant, page, texte)
    t = distant.ancien('tent', TENT, page)
    arrive(distant, t, distant.lire(t))
    distant.ancien('rejeu', REJEU, page, **{'fichier rejoué': ident(t)})
    code, sortie = distant.lancer('envoyer')
    assert 'gh issue create' not in sortie and re.search(r'reste sur ta machine : %s, rejeu-\w+ : ' % n[:-3], sortie), sortie


def test_envoyer_ne_montre_pas_un_colis_que_le_depot_refuserait(distant, monkeypatch):
    distant.proposer(source_B='bat mortality')
    monkeypatch.setattr(W, 'COLIS_SIGNES', 1000)
    code, sortie = distant.lancer('envoyer')
    assert code == 1 and 'colis trop gros' in sortie and 'alléger ce qui est joint' in sortie and 'gh issue create' not in sortie, sortie


def test_la_reservation_d_une_heure_ne_part_pas(distant):
    """Un essaim réserve à la minute, pour lui seul : au moment où quelqu'un l'accepterait, elle serait finie."""
    code, sortie = distant.lancer('prendre', 'controle', '--agent', 'x', '--vise', ident(distant.commune), '--minutes', '60')
    assert code == 0, sortie
    assert 'rien à envoyer' in distant.lancer('envoyer')[1]
    assert distant.lancer('prendre', 'controle', '--agent', 'y', '--vise', ident(distant.commune))[0] == 0
    assert distant.lancer('envoyer')[1].count('  prise-') == 1


def test_une_mise_a_jour_ratee_remet_tes_fichiers(distant):
    """Ta page est là-bas, et pas dans git ici : « recevoir » la retire pour laisser git la poser. Si git refuse ensuite, à cause d'un tout autre fichier, elle revient."""
    page = distant.proposer(source_B='bat mortality')
    fusionner(distant, colis(distant))
    la_bas = os.path.join(os.path.dirname(distant.clone), 'fusion')
    for d in (la_bas, distant.clone):
        with open(os.path.join(d, 'autre.txt'), 'w', encoding='utf-8') as h:
            h.write('changé dans ' + os.path.basename(d))
    git(la_bas, 'commit', '-q', '-am', 'ailleurs')
    git(la_bas, 'push', '-q', 'origin', 'tronc')

    def miens():
        return {f: open(os.path.join(distant.clone, f), encoding='utf-8').read() for f in dit_git(distant.clone, 'ls-files', '--others', '--exclude-standard')}
    avant = miens()
    code, sortie = distant.lancer('recevoir')
    assert code == 1 and 'mise à jour impossible' in sortie and any(ident(page) + '.md' in f for f in avant) and miens() == avant, sortie

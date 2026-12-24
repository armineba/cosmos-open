# -*- coding: utf-8 -*-
"""Les trous de juge/juger.py, inscrire.py et repondre.py, trouvés en remettant des fautes dans ces programmes : un essai par faute que test_juge.py laissait passer. Rien ne va sur le réseau."""
import io
import json
import os
import re
import subprocess
import types

import pytest

from test_juge import CHEF, MACHINE, I, J, R, Site, W, accepte, bac, colis, commentaire, commits, depot, distant, dit_git, fil, git, ident, jour_fixe, lire, lourd, machine, monde, page_prete, passer, tentatives, ticket, verdict_sur            # noqa: F401  (monde, machine et ce qui les porte : ce sont des décors)


# ------------------------------------------------------------------------------------------------- lire un ticket


def test_l_empreinte_voit_tout_sauf_les_fins_de_ligne():
    """L'accord porte sur un texte. Un blanc de plus change un tableau, un programme en Python, une phrase ; les fins de ligne, elles, changent toutes seules sur le site."""
    e = J.empreinte('si a :\n    b\n')
    assert e == J.empreinte('si a :\r\n    b\r\n') == J.empreinte('\nsi a :\n    b')
    assert len({e, *(J.empreinte(x) for x in ('si a :\n  b', 'si a :\nb', 'si a : b', 'si a :\n    b ', 'si a :\n\n    b'))}) == 6


def test_une_liste_sans_fin_s_arrete():
    """Quelqu'un qui inonde un ticket ne doit pas tenir la machine, ni prendre toutes les demandes permises."""
    demandes = []

    def demander(adresse):
        demandes.append(adresse)
        assert len(demandes) <= 50, 'la liste ne s\'arrête pas'
        return [{}] * 100
    assert len(J.tous(demander, 'x')) == 2000 and len(demandes) == 20
    demandes.clear()
    assert len(J.tous(demander, 'x?a=b', 3)) == 300 and demandes[-1] == 'x?a=b&per_page=100&page=3'


def test_seule_une_ligne_entiere_propose_un_accord():
    """Un verdict cite des mots de l'auteur du dépôt. Une commande écrite au milieu d'une phrase est à lui, pas à la machine."""
    e, piege = 'a' * 64, 'b' * 64
    for corps in ('Titre : `/admettre %s`' % piege, 'dit : /admettre %s' % piege, ' /admettre %s' % piege, '/admettre %s et la suite' % piege, '/admettre %sb' % piege, '/ADMETTRE %s' % piege):
        dit = commentaire(MACHINE, J.VERDICT + '\n' + corps)
        assert J.verdicts([dit]) == [] and J.dernier_verdict([dit])[1] is None, corps
        assert [x for x, _ in J.verdicts([commentaire(MACHINE, J.VERDICT + '\n/admettre %s\n%s' % (e, corps))])] == [e]


@pytest.mark.parametrize('signe', ['\u200b', '\u202e', '\u2066', '\ufeff', '\U000e0061', '\x1b', '\x00', '`', '\n'])
def test_un_mot_d_inconnu_se_cite_sans_signe_cache(signe):
    """Un signe qui retourne la ligne, ou qui ne se voit pas, ferait lire autre chose à la personne qui accepte."""
    vu = J.cite('avant%saprès' % signe)
    assert vu == '`avant après`' and J.cite(signe * 3) == '`?`'


def test_un_calcul_a_refaire_se_dit_a_la_tache_suivante(machine):
    """La tâche qui contrôle la forme dit « refaire=oui » : sans ce mot, celle qui lance les programmes ne part pas, et rien ne peut plus entrer avec un calcul."""
    texte = tentatives(machine, {'a.rs': 'un'})
    f, g = os.path.join(machine.hors, 't.json'), os.path.join(machine.hors, 'v.json')
    with open(f, 'w', encoding='utf-8') as h:
        json.dump({'number': 1, 'user': 'x', 'body': texte}, h)
    machine.capsys.readouterr()
    assert J.main(['--ticket', f, '--depot', machine.registre, '--forme', '--sortie', g]) == 0 and machine.capsys.readouterr().out == 'refaire=oui\n'


def test_un_programme_refuse_est_dit_faux_pas_a_rejuger(monkeypatch, capsys):
    """« À rejuger » veut dire : la faute est à cette machine. Un programme que le bac refuse, lui, n'est pas ce que son auteur annonce."""
    def refusee(fichiers):
        raise W.DitDuProgramme('programme refusé', 'tout est bon')
    monkeypatch.setattr(W, 'refaire', refusee)
    monkeypatch.setattr(J.sys, 'stdin', types.SimpleNamespace(buffer=io.BytesIO(b'{}')))
    J.refaire_ici()
    x = json.loads(capsys.readouterr().out)
    assert x['pareil'] is False and x['dit'].startswith('programme refusé'), x


def test_refait_se_lit_en_debut_de_ligne_seulement(machine):
    """Le verdict cite l'auteur du dépôt : le mot « refait », au milieu d'une ligne, ne vaut rien. Sinon le registre écrirait « rejeu » pour un calcul que personne n'a refait."""
    texte = tentatives(machine, {'a.rs': 'un'})
    tent, avant = re.search(r'tent-[0-9a-f]{32}', texte).group(0), commits(machine)
    oui, effet = '/admettre ' + J.empreinte(texte), '- ' + J.devenir(ident(machine.commune), 'sujet admis', 'sujet admis, tentée : ' + W.RELANCEE)
    for ligne, etat in (('- Sujet : Calcul de `%s` : **refait**, même réponse' % tent, 'sans verdict'), ('- Calcul de `%s` : **pas refait** : - Calcul de `%s` : **refait**' % (tent, tent), 'sans verdict'),
                        ('- Calcul de `%s` : **refait**, même réponse' % tent, 'inscrit')):
        code, reponses = passer(machine, ticket(texte, commentaire(MACHINE, '\n'.join([J.VERDICT, ligne, effet, oui])), commentaire(CHEF, oui)))
        assert [x['etat'] for x in reponses] == [etat] and commits(machine) == avant + (etat == 'inscrit'), (ligne, reponses)


def test_un_sujet_qui_entrerait_d_un_coup_se_dit(monde):
    """Une page absente la veille, et déjà dans la liste : c'est le plus grand effet qu'un accord puisse avoir. Une page qui va dans « à vérifier », elle, n'est pas un effet."""
    i, vide, w = ident(monde.commune), types.SimpleNamespace(prob={}), W.Wiki(os.path.join(monde.registre, 'wiki'))
    assert J.effets(vide, w, [i]) == [(i, 'absent', J.place(w, i))] and J.place(w, i).startswith('sujet admis') and J.dire_effet(vide, w, [i])[0].startswith('**Accepter ce dépôt change le wiki**')
    page = page_prete(monde)
    assert passer(monde, accepte(monde, page))[1][0]['etat'] == 'inscrit'
    w = W.Wiki(os.path.join(monde.registre, 'wiki'))
    neuf = re.search(r'prob-[0-9a-f]{32}', page).group(0)
    assert J.place(w, neuf) == 'à vérifier' and J.effets(vide, w, [neuf]) == []


def test_tous_les_fichiers_joints_sont_nommes():
    """La personne qui accepte lit ce qu'on lui nomme : le septième fichier est celui qu'on cache."""
    noms = ['f%02d.py' % k for k in range(15)]
    lignes = J.joints({'code-0123456789/' + n: 'x = 1\n' for n in noms})
    assert re.findall(r'`(f\d\d\.py)`', '\n'.join(lignes)) == noms and len(lignes) == 3 and all('À lire avant d\'accepter' in x for x in lignes)


def test_une_ligne_trop_longue_ne_se_montre_pas():
    """Le site coupe un commentaire trop long : ce qui suit la ligne, l'accord compris, ne se verrait plus. Le verdict dit qu'il manque une ligne, et rien ne peut être accepté."""
    juste = 'x' * J.LIGNE_MAX
    assert J.tenir(['un', juste, 'deux']) == (['un', juste, 'deux'], 0) and J.tenir(['un', juste + 'x', 'deux']) == (['un'], 2)
    r = J.resultat(lignes=['un', juste + 'x'])
    assert not r['bon'] and '/admettre' not in J.dire('texte', r) and 'et 1 ligne de plus, pas montrée' in J.dire('texte', r)


@pytest.mark.parametrize('pareil, calcul', [(False, 'faux'), (None, 'pas refait')])
def test_le_juge_ne_dit_bon_que_si_le_calcul_l_est(machine, pareil, calcul):
    """« bon » se décide deux fois, ici et dans la réponse : que l'une des deux tombe ne doit pas suffire. Et une commande lancée à la main rend 1."""
    machine.regler(pareil=pareil, dit='dit par la machine')
    texte = tentatives(machine, {'a.rs': 'un'})
    r = J.juger(texte, machine.registre)
    assert (r['bon'], r['calcul'], r['fautes']) == (False, calcul, []), r
    f = os.path.join(machine.hors, 'colis.md')
    with open(f, 'w', encoding='utf-8') as h:
        h.write(texte)
    assert J.main(['--colis', f, '--depot', machine.registre]) == 1 and '/admettre' not in machine.capsys.readouterr().out
    assert J.inerte(dict(r, bon=True))['bon'] is False and J.resultat(calcul=calcul)['bon'] is False and J.resultat()['bon'] is True


def test_les_fautes_pas_montrees_se_comptent():
    r = J.resultat(['faute %d' % k for k in range(J.FAUTES_VUES + 3)])
    assert r['fautes'][-1] == 'et 3 de plus' and len(r['fautes']) == J.FAUTES_VUES + 1 and '- `et 3 de plus`' in J.dire('texte', J.inerte(r))
    assert J.resultat(['faute'] * J.FAUTES_VUES)['fautes'] == ['faute'] * J.FAUTES_VUES


def test_mille_fautes_d_une_autre_machine_ne_font_pas_une_reponse():
    """Elle a compilé le programme d'un inconnu : ce qu'elle rend n'est pas sûr. Une réponse trop longue serait refusée par le site, et personne ne saurait rien."""
    r = J.inerte({'fautes': ['x' * 10 ** 5] * 1000, 'lignes': []})
    assert len(r['fautes']) <= J.FAUTES_VUES + 1 and not r['bon'] and len(J.dire('texte', r)) < J.OCTETS_VUS


def test_le_controle_de_forme_ne_dit_pas_oui_quand_des_lignes_manquent(monde, monkeypatch, tmp_path):
    f = tmp_path / 'colis.md'
    f.write_text(W.COLIS + '\nx', encoding='utf-8')
    for lignes, code in ((J.LIGNES_VUES, 0), (J.LIGNES_VUES + 1, 1)):
        for calcul in ('', 'pas refait'):                                                                   # « pas refait » est l'état normal de ce premier passage
            monkeypatch.setattr(J, 'juger', lambda *a, n=lignes, c=calcul, **k: J.resultat(lignes=['x'] * n, calcul=c))
            assert J.main(['--colis', str(f), '--depot', monde.registre, '--forme']) == code, (lignes, calcul)


def test_le_meme_texte_sous_un_autre_nom_se_relit():
    """Cent lignes d'un point : une colonne dans un .csv, une façon de cacher la suite dans un .txt. Les fautes gardées en mémoire ne doivent pas passer de l'un à l'autre."""
    texte = 'un\n' + '.\n' * 100 + 'ce qui est caché\n'
    for noms in (('a.csv', 'b.txt'), ('b.txt', 'a.csv')):
        W.fautes_du_texte.vus.clear()
        vu = {n: W.fautes_du_texte(texte, n) for n in noms}
        assert vu['a.csv'] == [] and len(vu['b.txt']) == 1, vu


def test_un_refus_du_site_n_est_pas_une_reponse(monkeypatch):
    """« gh api » écrit aussi le corps d'une erreur : du JSON qui se lit bien. Pris pour une réponse, « interdit » deviendrait « aucun commentaire »."""
    def rendre(code, corps):
        monkeypatch.setattr(J, 'subprocess', types.SimpleNamespace(run=lambda *a, **k: types.SimpleNamespace(returncode=code, stdout=corps, stderr=b'HTTP 403')))
    rendre(0, b'{"permission": "admin"}')
    assert J.gh('x') == {'permission': 'admin'}
    rendre(1, b'{"permission": "admin"}')
    with pytest.raises(RuntimeError, match='HTTP 403'):
        J.gh('x')


def test_un_commit_que_git_refuse_n_est_pas_une_inscription(monde):
    """Git a dit non (ici, un crochet) : dire « inscrit » fermerait le ticket, et le dépôt serait perdu."""
    t, avant = accepte(monde, page_prete(monde)), commits(monde)
    crochet = os.path.join(monde.registre, '.git', 'hooks', 'pre-commit')
    os.makedirs(os.path.dirname(crochet), exist_ok=True)
    with open(crochet, 'w', encoding='utf-8', newline='\n') as h:
        h.write('#!/bin/sh\nexit 1\n')
    os.chmod(crochet, 0o755)
    code, reponses = passer(monde, t)
    assert code == 1 and [x['etat'] for x in reponses] == ['panne'] and commits(monde) == avant and not dit_git(monde.registre, 'status', '--porcelain'), reponses
    with pytest.raises(RuntimeError):
        I.git(monde.registre, 'rev-parse', '--verify', 'absent')


def test_chaque_calcul_doit_avoir_ete_refait(machine):
    """Deux tentatives, un seul « refait » dans le verdict : l'autre entrerait sous son nom."""
    texte, avant = tentatives(machine, {'a.rs': 'un'}, {'a.rs': 'deux'}), commits(machine)
    un, deux = re.findall(r'(?m)^#### `(tent-[0-9a-f]{32})\.md`$', texte)
    oui, effet = '/admettre ' + J.empreinte(texte), '- ' + J.devenir(ident(machine.commune), 'sujet admis', 'sujet admis, tentée : ' + W.RELANCEE)
    for dits, etat in (([un], 'sans verdict'), ([deux], 'sans verdict'), ([un, deux], 'inscrit')):
        verdict = '\n'.join([J.VERDICT, *('- Calcul de `%s` : **refait**, même réponse' % x for x in dits), effet, oui])
        code, reponses = passer(machine, ticket(texte, commentaire(MACHINE, verdict), commentaire(CHEF, oui)))
        assert [x['etat'] for x in reponses] == [etat] and commits(machine) == avant + (etat == 'inscrit'), (dits, reponses)


def test_un_colis_en_faute_n_est_pas_dit_deja_la(monde):
    """Le juge ne propose pas d'accord sur ce texte ; si une ligne s'y trouvait quand même, il ne s'inscrit pas, et le ticket ne se ferme pas."""
    texte, avant = page_prete(monde).replace('\n#### `prob-', '\n#### `../prob-'), commits(monde)
    oui = '/admettre ' + J.empreinte(texte)
    assert W.ouvrir_colis(J.normal(texte))[1]
    code, reponses = passer(monde, ticket(texte, commentaire(MACHINE, J.VERDICT + '\n' + oui), commentaire(CHEF, oui)))
    assert [x['etat'] for x in reponses] == ['refuse'] and 'Accepté, mais le dépôt ne peut pas entrer' in reponses[0]['dit'] and commits(monde) == avant, reponses


def test_un_registre_qui_ne_se_verifie_plus_ne_s_enregistre_pas(monde, monkeypatch):
    """Le dernier contrôle avant le commit : s'il dit non, rien ne reste, ni dans git, ni sur le disque."""
    t, avant, vrai = accepte(monde, page_prete(monde)), commits(monde), J.echec
    monkeypatch.setattr(J, 'echec', lambda wiki: ('« wiki.py verifier --strict »', ['une faute']) if os.path.realpath(wiki) == os.path.realpath(os.path.join(monde.registre, 'wiki')) else vrai(wiki))
    code, reponses = passer(monde, t)
    assert code == 1 and [x['etat'] for x in reponses] == ['panne'] and commits(monde) == avant and not dit_git(monde.registre, 'status', '--porcelain', '--ignored', '--', 'atelier'), reponses


def test_le_journal_ne_nomme_que_les_calculs_de_ce_depot(machine):
    """La première tentative est déjà dans le registre, sous le nom d'un autre : le second dépôt, qui la joint encore, ne la prend pas à son compte."""
    un, tout = tentatives(machine, {'a.rs': 'un'}), tentatives(machine, {'a.rs': 'un'}, {'a.rs': 'deux'})
    assert passer(machine, accepte(machine, un, de='anna'))[1][0]['etat'] == 'inscrit'
    code, reponses = passer(machine, accepte(machine, tout, numero=2, de='bruno'))
    with open(os.path.join(machine.registre, 'atelier', 'depots.jsonl'), encoding='utf-8') as h:
        lignes = [json.loads(x) for x in h]
    a, b = re.findall(r'(?m)^#### `(tent-[0-9a-f]{32})\.md`$', tout)
    deja, = re.findall(r'(?m)^#### `(tent-[0-9a-f]{32})\.md`$', un)
    assert reponses[0]['etat'] == 'inscrit' and [x['tentatives'] for x in lignes[-2:]] == [[deja], [b if deja == a else a]], (reponses, lignes)


@pytest.mark.parametrize('rate', [False, True])
def test_inscrire_ne_touche_qu_au_wiki_et_a_l_atelier(monde, monkeypatch, rate):
    """Le registre est un dossier d'une personne : ce qu'elle y a posé ailleurs n'est ni enregistré quand tout va bien, ni effacé quand un dépôt tombe."""
    a_elle, vrai = os.path.join(monde.registre, 'mes_notes', 'a_garder.txt'), J.echec
    os.makedirs(os.path.dirname(a_elle))
    with open(a_elle, 'w', encoding='utf-8') as h:
        h.write('à moi')
    t = accepte(monde, page_prete(monde))
    if rate:
        monkeypatch.setattr(J, 'echec', lambda wiki: ('x', ['une faute']) if os.path.realpath(wiki) == os.path.realpath(os.path.join(monde.registre, 'wiki')) else vrai(wiki))
    code, reponses = passer(monde, t)
    assert [x['etat'] for x in reponses] == ['panne' if rate else 'inscrit'] and os.path.exists(a_elle), reponses
    assert dit_git(monde.registre, 'status', '--porcelain') == ['?? mes_notes/']


def test_le_premier_ticket_ne_se_lit_qu_une_fois(monde):
    """Il est aussi dans la liste. Lu deux fois, il s'inscrit puis se retrouve « déjà là » : c'est cette phrase-là que son auteur recevrait, deux fois."""
    texte = page_prete(monde)
    v, oui = commentaire(MACHINE, verdict_sur(monde, texte)), commentaire(CHEF, '/admettre ' + J.empreinte(texte))
    tickets, avis = lire(Site([fil(texte, v, oui, numero=n) for n in (7, 8)], {'chef': 'admin'}), premier=7)
    assert [t['number'] for t in tickets] == [7, 8] and avis == []


@pytest.mark.parametrize('panne', [subprocess.TimeoutExpired('gh', 60), OSError('gh absent')])
def test_une_reponse_trop_lente_n_arrete_pas_les_suivantes(monkeypatch, panne):
    """Le registre est déjà envoyé : chaque ticket attend sa réponse. Celui qui a raté reste ouvert, le passage d'après la lui donnera."""
    vus = []

    def run(a, **k):
        vus.append(a[2:4])
        if a[3] == '7':
            raise panne
        return types.SimpleNamespace(returncode=0, stdout=b'', stderr=b'')
    monkeypatch.setattr(I.subprocess, 'run', run)
    assert I.repondre('a/b', [{'number': n, 'etat': 'inscrit', 'dit': 'oui'} for n in (7, 8)]) == 1 and vus == [['comment', '7'], ['comment', '8'], ['close', '8']]


@pytest.mark.parametrize('ou, texte', [('wiki/README.md', None), ('atelier/pistes/note.txt', 'un travail en cours')])
def test_un_registre_en_plein_travail_n_est_pas_touche(monde, ou, texte):
    """Un changement pas enregistré partirait dans le commit d'un autre, sous son numéro de ticket ; et s'il tombe, « défaire » l'effacerait."""
    t, avant, f = accepte(monde, page_prete(monde)), commits(monde), os.path.join(monde.registre, *ou.split('/'))
    os.makedirs(os.path.dirname(f), exist_ok=True)
    with open(f, 'a', encoding='utf-8') as h:
        h.write(texte or '\nune ligne de plus\n')
    etat = dit_git(monde.registre, 'status', '--porcelain', '-uall')
    assert len(etat) == 1
    assert passer(monde, t) == (1, []) and commits(monde) == avant and dit_git(monde.registre, 'status', '--porcelain', '-uall') == etat


def test_le_ticket_qui_vient_d_etre_accepte_passe_d_abord(monde, monkeypatch, tmp_path):
    """Sa place ne dépend pas de la file : si le passage est coupé, c'est lui qui est entré."""
    textes = [page_prete(monde), page_prete(monde, source_B='wax deposition', Question='La cire bouche-t-elle les tuyaux du réseau ?')]
    tous = {J.empreinte(x): x for x in textes + colis(monde)}
    tickets = [accepte(monde, x, numero=n) for n, x in zip((1, 9), list(tous.values()))]
    monkeypatch.setattr(I, 'lire_github', lambda depot, premier=0: (tickets, []))
    monkeypatch.setattr(I, 'intrus', lambda *a, **k: [], raising=False)                                    # le dépôt public demande d'abord au site qui a écrit dans le registre : aucun essai n'appelle le vrai
    vus, vrai = [], I.inscrire
    monkeypatch.setattr(I, 'inscrire', lambda t, registre: vus.append(t['number']) or vrai(t, registre))
    assert I.main(['--github', 'a/b', '--registre', monde.registre, '--premier', '9', '--reponses', str(tmp_path / 'r.json')]) == 0 and vus == [9, 1]


def test_une_reponse_imitee_ne_fait_pas_taire_la_vraie(monde):
    """N'importe qui peut écrire notre marque dans un commentaire : seule celle de la machine compte pour « déjà dit »."""
    t = accepte(monde, page_prete(monde))
    marque = I.REPONSE % ('inscrit', J.empreinte(J.entier(t)))
    for qui in ({'user': 'quelqu-un', 'type': 'User'}, {'user': 'github-actions[bot]', 'type': 'User'}):
        t['comments'].append(commentaire(qui, marque + '\nInscrit. Merci.'))
    code, reponses = passer(monde, t)
    assert code == 0 and [x['etat'] for x in reponses] == ['inscrit'] and reponses[0]['dit'].startswith(marque), reponses
    t['comments'].append(commentaire(MACHINE, reponses[0]['dit'], change='2026-12-24T10:00:00Z'))           # retouchée : ce n'est plus la sienne
    assert len(passer(monde, t)[1]) == 1


@pytest.mark.parametrize('rendu', [0, 1, '', 'oui', [], [True]])
def test_un_resultat_qui_n_est_ni_oui_ni_non_ne_vaut_pas_oui(machine, monkeypatch, rendu):
    """Un bac à sable abîmé rend un zéro : le verdict disait « pas ce qui est annoncé », et proposait quand même l'accord."""
    vrai = J.subprocess.run
    dit = json.dumps({'pareil': rendu, 'dit': 'x', 'programme': 'a.rs', 'fonction': 'f', 'donnees': '', 'rend': '7'}).encode()
    monkeypatch.setattr(J.subprocess, 'run', lambda a, *b, **k: J.subprocess.CompletedProcess(a, 0, dit, b'') if '--refaire' in a else vrai(a, *b, **k))
    assert J.refaire({}) == {'pareil': None, 'dit': 'le bac à sable s\'est arrêté sans réponse'}
    assert 'refait**, ' not in J.dire_calcul('tent-x', {}, {'pareil': rendu, 'dit': 'x'})


def test_un_passage_incomplet_se_voit_dans_le_code(monde, monkeypatch, tmp_path):
    """Un ticket pas lu n'empêche pas les autres d'entrer, mais la tâche doit finir en rouge : sinon personne ne regarde."""
    t = accepte(monde, page_prete(monde))
    monkeypatch.setattr(I, 'intrus', lambda *a, **k: [], raising=False)
    for avis, code in ((['ticket 5 : pas lu (HTTP 500)'], 1), ([], 0)):
        monkeypatch.setattr(I, 'lire_github', lambda depot, premier=0, a=avis: ([t], a))
        assert I.main(['--github', 'a/b', '--registre', monde.registre, '--reponses', str(tmp_path / 'r.json')]) == code


@pytest.mark.parametrize('verdict', [b'{"bon": true', b'\xff\xfe', b'[' * 100000, b'', json.dumps({'bon': True, 'lignes': [], 'fautes': [], 'reste': 'x' * 300000}).encode(), b'[]', b'"bon"', b'3'],
                         ids=['coupé', 'pas du texte', 'sans fond', 'vide', 'trop gros', 'une liste', 'un mot', 'un nombre'])
def test_un_verdict_qui_ne_se_lit_pas_se_dit(monde, tmp_path, capsys, verdict):
    """L'autre machine a compilé le programme d'un inconnu : ce fichier peut contenir n'importe quoi. La personne reçoit quand même une réponse, et jamais d'accord."""
    f, g = tmp_path / 'ticket.json', tmp_path / 'verdict.json'
    f.write_text(json.dumps({'body': page_prete(monde)}), encoding='utf-8')
    g.write_bytes(verdict)
    capsys.readouterr()
    assert R.main(['--ticket', str(f), '--verdict', str(g)]) == 0
    dit = capsys.readouterr().out
    assert 'pas fini' in dit and '/admettre' not in dit, dit

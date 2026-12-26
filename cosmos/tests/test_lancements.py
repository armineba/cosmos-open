# -*- coding: utf-8 -*-
"""Les fichiers de lancement et les programmes qu'ils appellent vont-ils ensemble, et gardent-ils leurs droits ?

Il échoue si un fichier appelle un programme, une option ou une liste de paquets qui n'existe pas, s'il change un droit, ou s'il ouvre un déclencheur dangereux."""
import os
import re
import shutil
import subprocess
import sys

import pytest

yaml = pytest.importorskip('yaml')
ICI = os.path.dirname(os.path.abspath(__file__))
RACINE = os.path.dirname(os.path.dirname(ICI))
DOSSIER = os.path.join(RACINE, '.github', 'workflows')
FICHIERS = ['controle.yml', 'inscrire.yml', 'juger.yml', 'portier.yml']
DECLENCHEURS = {'controle.yml': {'pull_request'}, 'juger.yml': {'issues', 'issue_comment'}, 'portier.yml': {'issues', 'issue_comment', 'schedule', 'workflow_dispatch'},
                'inscrire.yml': {'push', 'issue_comment', 'schedule', 'workflow_dispatch', 'workflow_run'}}
DROITS = {'controle.yml': {'controle': {'contents': 'read'}}, 'inscrire.yml': {'inscrire': {'contents': 'write', 'issues': 'write'}},
          'juger.yml': {'trier': {'contents': 'read', 'issues': 'read', 'actions': 'read'}, 'juger': {'contents': 'read'}, 'repondre': {'contents': 'read', 'issues': 'write'}},
          'portier.yml': {'portier': {'contents': 'read', 'issues': 'write', 'pull-requests': 'write'}}}


def lire(nom):
    with open(os.path.join(DOSSIER, nom), encoding='utf-8') as f:
        texte = f.read()
    j = yaml.safe_load(texte)
    return texte, j, j.get('on', j.get(True))                 # pour yaml, « on » veut dire vrai


def etapes(j):
    return [(tache, e) for tache, t in j['jobs'].items() for e in t['steps']]


def test_rien_d_autre_ne_se_lance():
    assert sorted(os.listdir(DOSSIER)) == FICHIERS


@pytest.mark.parametrize('nom', FICHIERS)
def test_ce_qui_est_appele_existe(nom):
    _, j, _ = lire(nom)
    manque = []
    for tache, e in etapes(j):
        for ligne in e['run'].split('\n'):
            for x in re.findall(r'(?<![\w/])(?:/jeu/)?(?:code/)?((?:juge|cosmos|(?:wiki/)?outils)/[\w./-]+\.(?:py|txt|sh))', ligne):
                vrai = os.path.join(RACINE, 'wiki' if x.startswith('outils/') else '', x)
                if not os.path.isfile(vrai):
                    manque.append('%s, tâche %s : %s n\'existe pas' % (nom, tache, x))
                elif x.startswith(('juge/', 'outils/', 'wiki/outils/')) and x.endswith('.py'):
                    with open(vrai, encoding='utf-8') as f:
                        source = f.read()
                    reste = re.sub(r'\$\([^)]*\)', '', ligne.split(x, 1)[1])                             # sans « $(git … ) », qui a ses propres options
                    manque += ['%s, tâche %s : %s ne connaît pas l\'option %s' % (nom, tache, x, o) for o in re.findall(r'(?<![\w-])--[a-z][a-z-]*', reste) if "'%s'" % o not in source]
    assert not manque, '\n' + '\n'.join(dict.fromkeys(manque))


@pytest.mark.parametrize('nom', FICHIERS)
def test_les_droits_ne_bougent_pas(nom):
    texte, j, quand = lire(nom)
    assert set(quand) == DECLENCHEURS[nom]                    # jamais pull_request_target ; workflow_run pour l'inscription seule : les trois essais suivants, et test_juge.py pour qui le lance
    assert j['permissions'] == {} and {t: x['permissions'] for t, x in j['jobs'].items()} == DROITS[nom]
    assert 'secrets.' not in texte and all('timeout-minutes' in t and t['runs-on'] == 'ubuntu-24.04' for t in j['jobs'].values())
    for tache, e in etapes(j):
        assert 'uses' not in e and '${{' not in e['run'], tache                 # ni programme d'un autre, ni texte d'un inconnu collé dans une commande
        if 'write' in str(j['jobs'][tache]['permissions']):
            assert not re.search(r'juger\.py|rustup|faire_bibliotheque|pip install|unshare', e['run']), tache          # qui peut écrire ne lance rien d'un inconnu


def test_l_inscription_ne_suit_que_la_fin_du_juge():
    """Par son nom : changé d'un seul côté, plus aucun passage ne partirait, et rien ne le dirait."""
    assert lire('inscrire.yml')[2]['workflow_run'] == {'workflows': [lire('juger.yml')[1]['name']], 'types': ['completed']}
    assert [lire(n)[1]['name'] for n in FICHIERS].count('juger') == 1


def test_rien_de_l_evenement_n_entre_dans_un_passage():
    """Titre du ticket, branche, message : l'événement en porte, écrits par n'importe qui. Le passage n'en compare que trois champs, avant de partir ; ses commandes ne connaissent que ces quatre variables, et ne prennent
    ni l'événement entier, ni un fichier laissé par le contrôle."""
    _, j, _ = lire('inscrire.yml')
    tache = j['jobs']['inscrire']
    portes = j['concurrency'].pop('group'), tache.pop('if')
    for porte in portes:
        assert set(re.findall(r'workflow_run\.([\w.]+)', porte)) == {'actor.login', 'conclusion', 'event'}
    assert set(re.findall(r'\$\{\{ *(.*?) *\}\}', str(j))) == {'github.repository', 'github.token', 'github.event.issue.number || inputs.numero', '!cancelled()'}
    commandes = '\n'.join(e['run'] for e in tache['steps'])
    assert set(re.findall(r'\$\{?(\w+)', commandes)) == {'DEPOT', 'NUMERO', 'GITHUB_EVENT_NAME', 'code'} and not re.search(r'printenv|artifact|run download|\bruns?/|event\.json', commandes)
    assert set(re.findall(r'GITHUB_\w+', commandes)) == {'GITHUB_EVENT_NAME'} and not re.search(r'python3 (?!code/)|\benv\b(?! -u GH_TOKEN python3 code/)', commandes)           # ni par python, ni par la liste des variables


def test_la_porte_et_le_budget_sont_ecrits_au_mot_pres():
    """« startsWith » ou « contains » à la place de « == », et « chef2 », un nom que n'importe qui peut prendre, passait pour « chef ». Une fin ou un événement de plus, un autre compteur du site : aucun essai ne tombait.
    Et un passage annulé en route perdrait ses réponses."""
    _, j, _ = lire('inscrire.yml')
    porte = ("(github.event.workflow_run.actor.login == github.repository_owner && github.event.workflow_run.conclusion == 'success' && "
             "contains(fromJSON('[\"issues\", \"issue_comment\"]'), github.event.workflow_run.event))")
    for x in (j['concurrency']['group'], j['jobs']['inscrire']['if']):
        assert ' '.join(x.split()).count(porte) == 1 and x.count('github.event.workflow_run') == 3
    assert set(j['concurrency']) == {'group', 'queue'} and 'concurrency' not in j['jobs']['inscrire']               # pas de « cancel-in-progress »
    assert j['jobs']['inscrire']['steps'][0]['run'].count('! [ "$(timeout 20 gh api rate_limit --jq .resources.core.remaining)" -ge 600 ]') == 1


def test_les_deux_langues_disent_quand_un_passage_part_et_le_temps_qui_reste():
    with open(os.path.join(RACINE, 'CONTRIBUTING.md'), encoding='utf-8') as f:
        francais, anglais = f.read().split('\n## In English\n')
    assert francais.count('dès la fin du contrôle') == 2 and 'ferme le ticket avant que la machine y réponde' in francais
    assert anglais.count('as soon as the check ends') == 2 and 'close the issue before the machine replies to it' in anglais


def test_le_tableau_ne_gene_pas_l_inscription():
    """Le calcul vient après l'inscription, dans une étape qui a le droit d'échouer, avec sa propre durée. Il n'a pas le jeton, et n'envoie que la branche où l'inscription écrit déjà."""
    inscrit, tableau = lire('inscrire.yml')[1]['jobs']['inscrire']['steps']
    assert 'inscrire.py' in inscrit['run'] and 'push' in inscrit['run'] and 'tableau' not in inscrit['run'] and not inscrit.get('continue-on-error')
    assert tableau['continue-on-error'] is True and tableau['timeout-minutes'] <= 2 and 'env' not in tableau and tableau['if'] == '${{ !cancelled() }}'
    assert tableau['run'].startswith('env -u GH_TOKEN python3 code/wiki/outils/tableau.py --registre registre --enregistrer && ') and re.findall(r'git .*?push[^|&]*', tableau['run']) == ['git -C registre push -q origin HEAD:registre ']


def test_un_robot_ne_fait_pas_taire_le_juge_et_les_machines_sont_bornees():
    _, j, _ = lire('juger.yml')
    si = j['jobs']['trier']['if']
    assert j['jobs']['juger']['concurrency']['group'].startswith('calcul-') and 'changes.body' in si and 'issue.comments' not in si and 'issue.state' not in si and '-gt 60 ]' in str(j['jobs']['trier']['steps'])


# ------------------------------------------------------------------------------- la tâche qui lance le programme d'un inconnu : un essai par réglage

def du_juge():
    """(les étapes de la tâche « juger », celle qui refait le calcul)"""
    e = lire('juger.yml')[1]['jobs']['juger']['steps']
    calcul, = [x for x in e if 'juger.py' in x['run'] and '--forme' not in x['run']]
    return e, calcul


def cage():
    with open(os.path.join(RACINE, 'juge', 'cage.sh'), encoding='utf-8') as f:
        return f.read()


@pytest.mark.parametrize('nom', FICHIERS)
def test_le_jeton_ne_touche_jamais_le_disque(nom):
    """« actions/checkout » l'écrit en clair dans .git/config, sauf persist-credentials: false. Ici, aucune action : « git clone », et un mot de passe que git demande à une variable de l'étape."""
    texte, j, _ = lire(nom)
    assert 'uses:' not in texte and not re.search(r'extraheader|x-access-token:|credential\.helper *(?:store|cache)|git (?:-C \w+ )?config (?!--global user\.)|gh auth (?:login|setup-git)|\.netrc', texte)
    assert 'credential.https://github.com.helper' in texte and '$GH_TOKEN' in texte and not re.search(r'(?:https?://|>+ *\S*).*\$\{?GH_TOKEN', texte)


def test_la_tache_qui_juge_n_a_qu_un_jeton_de_lecture_et_dans_sa_premiere_etape():
    """Il ne sert qu'à prendre le code, ce qu'un dépôt privé demande ; lire un dépôt public n'est un secret pour personne."""
    e, calcul = du_juge()
    j = lire('juger.yml')[1]['jobs']
    assert j['juger']['permissions'] == {'contents': 'read'} and not re.search('(?i)token|secret', str(j['juger'].get('env')))
    assert ['GH_TOKEN' in str(x.get('env')) for x in e] == [True] + [False] * (len(e) - 1) and 'env' not in calcul
    assert j['repondre']['needs'] == ['trier', 'juger'] and not re.search(r'rustc|cage\.sh|juger\.py', str(j['repondre']['steps']))          # qui écrit la réponse ne compile rien


def test_le_calcul_se_fait_hors_du_dossier_de_la_tache():
    """Ni le clone et son .git, ni rien du dossier de la tâche : des fichiers sortis de l'historique, dans /jeu."""
    e, calcul = du_juge()
    pret, = [x['run'] for x in e if 'faire_bibliotheque.py' in x['run']]
    assert all('git -C %s archive HEAD | tar -x -C /jeu/%s' % (x, x) in pret for x in ('code', 'registre')) and 'cp ticket.json /jeu/' in pret and '.git' not in pret and 'COSMOS_RUST=/jeu/rust' in pret
    lance = [l for l in calcul['run'].split('\n') if 'cage.sh' in l]
    assert len(lance) == 1 and re.fullmatch(r'sudo sysctl -q -w kernel\.core_pattern=core && sudo timeout -k 10 600 bash code/juge/cage\.sh /jeu/venv/bin/python /jeu/code/juge/juger\.py(?: --\w+ /jeu/[\w./]+)+ \|\| true', lance[0].strip()), lance


def test_ce_que_le_calcul_rend_n_est_pas_un_lien():
    """Le programme écrit dans /jeu/sortie. Un lien vers un fichier de la tâche, suivi par l'étape d'après, le publiait."""
    _, calcul = du_juge()
    assert '[ -s "$v" ] && [ -f "$v" ] && [ ! -L "$v" ] && [ "$(stat -c %s "$v")" -lt 90000 ]' in calcul['run'] and calcul['run'].count('/jeu/sortie/verdict.json') == 2


@pytest.mark.parametrize('morceau', [
    'unshare --mount --net --ipc --uts --pid --fork --kill-child', 'chroot "$R"', '--reuid 65534 --regid 65534 --clear-groups', '--inh-caps=-all --ambient-caps=-all --bounding-set=-all --no-new-privs', '/usr/bin/env -i ',
    '[ "$d" -le 2 ] || eval "exec $d>&-"', 'un fichier de dehors est resté ouvert', 'os.ST_RDONLY', 'os.ST_NOSUID', 'montrer /usr "$R/usr" ro', 'montrer "$JEU" "$R/jeu" ro', 'mount -o remount,ro,nosuid,nodev "$R"', 'dans "$@" < /dev/null > /dev/null 2>&1'])
def test_la_cage_garde_chacun_de_ses_verrous(morceau):
    assert cage().count(morceau) == 1, morceau


def test_la_cage_ne_montre_rien_d_autre():
    """Ce qu'elle monte se compte. Un dossier de plus (/home, /run, /var, /etc) est à refuser : c'est là que GitHub garde les fichiers de la tâche."""
    monte = re.findall(r'\b(?:montrer|mount --bind) "?([^" ]+)', cage())
    assert sorted(set(monte) - {'()'}) == ['$1', '$JEU', '$JEU/$x', '$JEU/tmp', '/$x', '/dev/$x', '/usr'], monte
    assert re.findall(r'(?m)^for x in ([^;$]+); do', cage()) == ['bin sbin lib lib32 lib64 libx32', 'null zero random urandom'] and re.search(r'(?m)^ECRIT="(.*)"$', cage())[1] == 'sortie tmp rust/tmp rust/enveloppes'


@pytest.mark.skipif(not (sys.platform == 'linux' and os.geteuid() == 0 and shutil.which('unshare') and shutil.which('setpriv')), reason='demande Linux et les droits d\'administrateur')
def test_la_cage_tient(tmp_path):
    """La vraie, avec sa sonde. Un faux secret dans le dossier de la tâche et un dans /home ne se lisent pas ; le lien laissé dans /jeu/sortie se voit."""
    if os.path.exists('/jeu'):
        pytest.skip('/jeu existe déjà sur cette machine')
    faux = tmp_path / 'secret.txt'
    faux.write_text('MARQUE')
    try:
        for x in ('code', 'registre', 'rust'):
            os.makedirs('/jeu/' + x)
        lancer = lambda *a, **k: subprocess.run(['bash', os.path.join(RACINE, 'juge', 'cage.sh'), *a], capture_output=True, text=True, timeout=60, **k)
        r = lancer('/usr/bin/true', env=dict(os.environ, GH_TOKEN='MARQUE'))
        if r.returncode == 1 and 'unshare' in r.stderr:
            pytest.skip('cette machine ne laisse pas faire de cage : ' + r.stderr[:200])
        assert r.returncode == 0, r.stderr
        code = ("import os\nl = []\nfor f in (%r, '/home', '/etc/passwd', '/proc/1/environ', '/proc/1/root/etc/passwd', '/jeu/code/neuf', '/jeu/neuf'):\n"
                "    try:\n        l.append(str(os.listdir(f)) if os.path.isdir(f) else open(f, 'w' if 'neuf' in f else 'r').read())\n    except OSError:\n        l.append('non')\n"
                "open('/jeu/sortie/dit.txt', 'w').write(' '.join(l) + ' ' + ' '.join(os.environ))\nos.symlink(%r, '/jeu/sortie/verdict.json')" % (str(faux), str(faux)))
        assert lancer('/usr/bin/python3', '-I', '-c', code).returncode == 0
        with open('/jeu/sortie/dit.txt') as f:
            dit = f.read()
        assert dit.startswith('non ' * 7) and 'MARQUE' not in dit and 'GH_TOKEN' not in dit and os.path.islink('/jeu/sortie/verdict.json'), dit
    finally:
        if os.path.isdir('/jeu/sortie'):
            shutil.rmtree('/jeu')

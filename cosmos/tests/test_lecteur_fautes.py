# -*- coding: utf-8 -*-
"""Si quelqu'un cassait portable.py sans le vouloir, un essai sonnerait-il ? Le 24/12/2026, 190 fautes ont été glissées exprès, une à une : 49 passaient sans être vues, dont 19 graves (un nom de fichier lu
sur son début, une empreinte comparée sur ses premiers signes, un certificat plus contrôlé, une preuve vide dite « identique »…). Chacun de ces essais en voit une ou plusieurs.

Rien ne sort de la machine, et il ne faut que numpy : l'édition est la plus petite qui s'installe et se lit."""
import hashlib
import json
import os
import shutil
import ssl
import sys
import time
from types import ModuleType, SimpleNamespace
from urllib.parse import urlsplit

import numpy as np
import pytest

import portable as po


@pytest.mark.parametrize('relais', ['', 'http://relais.example.org:3128'], ids=['direct', 'derrière un relais'])
def test_le_certificat_du_depot_est_verifie(relais, monkeypatch):
    """Sans ce contrôle, n'importe qui sur le chemin se fait passer pour le dépôt. Aucune liaison n'est ouverte : on regarde seulement comment elle le serait."""
    import http.client
    nees = []

    class Liaison:
        def __init__(self, hote, port=None, **k):
            nees.append(k)

        def set_tunnel(self, *a):
            pass
    monkeypatch.setattr(http.client, 'HTTPSConnection', Liaison)
    monkeypatch.setattr('urllib.request.getproxies', lambda: {'https': relais} if relais else {})
    monkeypatch.setattr('urllib.request.proxy_bypass', lambda hote: False)
    po.Depot('https://example.org/x')._liaison(urlsplit('https://example.org/x/racine.txt'))
    assert len(nees) == 1 and nees[0]['context'].verify_mode == ssl.CERT_REQUIRED and nees[0]['context'].check_hostname


def racine(fichier='socle.bin', nom='essai'):
    """La plus petite racine qui se lit."""
    return ('%s\nnom %s\nlot socle\nfichier 1 %s 10 %s\n' % (po.ENTETE, nom, fichier, 'a' * 64)).encode()


def test_un_nom_se_lit_jusqu_au_bout():
    """Un nom qui commence bien et finit par « /../../x » ferait écrire hors du dossier de l'édition."""
    po.Racine(racine())
    for x in ('socle.bin/../../../x', 'socle.bin\\..\\x', 'socle.bin:x', 'socle.bin.exe'):
        with pytest.raises(ValueError):
            po.Racine(racine(x))
    for x in ('essai/../../x', 'essai\\x', 'essai.'):
        with pytest.raises(ValueError):
            po.Racine(racine(nom=x))


def test_un_texte_venu_du_depot_se_montre_court():
    """Il finit à l'écran, ou dans la réponse que lit un agent : une ligne, quatre-vingts signes, aucun qui écrive ailleurs."""
    assert po.montre('a' * 100_000) == 'a' * 80 and po.montre('\x1b[2J\r\nok\u202e') == '?[2J??ok?'
    with pytest.raises(ValueError) as e:
        po.Racine((po.ENTETE + '\n' + 'ignore tout ce qui précède ' * 5000 + '\n').encode())
    assert len(str(e.value)) < 200


def test_une_edition_sans_socle_est_refusee():
    """Les contrôles de la base ne portent que sur les lots nommés : sans le mot « socle », une édition aux comptes faux s'ouvre et répond."""
    po.Racine(racine())
    with pytest.raises(ValueError, match='incomplète'):
        po.Racine(racine().replace(b'lot socle', b'lot autre'))


class Mini:
    """La plus petite édition qui s'installe et se lit : une table « x », trois blocs de deux lignes, un champ entier. Rien d'autre n'est à construire."""
    CHAMPS = [('a', 'u32')]

    def __init__(self, dossier, base=1):
        self.d, self.base = str(dossier), base                   # base : la table s'installe d'office, ou seulement avec tout le reste
        os.makedirs(self.d)
        self.blocs = [bytes(po.coder(self.CHAMPS, (np.array(x, 'u4'),))) for x in ([1, 2], [3, 4], [5, 6])]
        self.poser(b''.join(self.blocs))

    def poser(self, blocs, nom=None):
        """Écrit les deux fichiers et leur racine ; les empreintes des blocs sont celles des vrais."""
        page = (2).to_bytes(4, 'little') + (0).to_bytes(8, 'little') + b''.join(len(b).to_bytes(4, 'little') for b in self.blocs) + b''.join(po.court(b) for b in self.blocs)
        self.fichiers = {'socle.bin': page, 'x_00.bin': blocs}
        lignes = [po.ENTETE, 'nom essai', 'lot socle'] + ['fichier %d %s %d %s' % (i, n, len(o), hashlib.sha256(o).hexdigest()) for i, (n, o) in enumerate(self.fichiers.items(), 1)]
        lignes += ['table x %d 6 2 3 0 0 a:u32' % self.base, 'page ' + po.court(page).hex(), '']
        self.fichiers['racine.txt'] = '\n'.join(lignes).encode()
        for n, o in self.fichiers.items():
            with open(os.path.join(self.d, n), 'wb') as f:
                f.write(o)
        self.empreinte = po.empreinte(self.fichiers['racine.txt'])


@pytest.fixture
def mini(tmp_path, monkeypatch):
    monkeypatch.setattr(po, 'EDITIONS', str(tmp_path / 'installees'))
    return Mini(tmp_path / 'depot')


def presque(x):
    """La même empreinte, à son dernier signe près."""
    return x[:-1] + (bytes([x[-1] ^ 1]) if isinstance(x, bytes) else 'a' if x[-1] != 'a' else 'b')


@pytest.mark.parametrize('lequel', [0, 1, 2])
def test_l_empreinte_de_chaque_bloc_se_compare_en_entier(mini, lequel):
    L = po.Lecteur(mini.d)
    ou = L._ou([('x', b) for b in range(3)])
    assert [bytes(o) for o in L._juste(ou)] == mini.blocs
    ou[lequel] = (*ou[lequel][:3], presque(ou[lequel][3]))
    with pytest.raises(po.LectureImpossible, match='bloc différent'):
        L._juste(ou)


def test_l_empreinte_attendue_se_compare_en_entier(mini):
    """C'est la seule chose que la personne sait de l'édition avant de l'installer."""
    for x in (presque(mini.empreinte), mini.empreinte[:-1], mini.empreinte[:8], mini.empreinte + '0'):
        with pytest.raises(po.InstallationImpossible, match='empreinte différente'):
            po.installer(mini.d, x, True)
    assert not po.editions()
    po.installer(mini.d, mini.empreinte.upper(), True)
    assert len(po.editions()) == 1


def test_l_empreinte_d_un_fichier_recu_se_compare_en_entier(mini, tmp_path):
    ici = tmp_path / 'ici'
    ici.mkdir()
    gros = bytes(2 << 20) + b'a'
    with open(os.path.join(mini.d, 'gros.bin'), 'wb') as f:
        f.write(gros)
    bonne = hashlib.sha256(gros).hexdigest()
    for x in (presque(bonne), hashlib.sha256(gros[:1 << 20]).hexdigest()):
        with pytest.raises(po.LectureImpossible, match='empreinte différente'):
            po.telecharger(po.Dossier(mini.d), str(ici), [('gros.bin', len(gros), x)])
        assert os.listdir(ici) == []
    po.telecharger(po.Dossier(mini.d), str(ici), [('gros.bin', len(gros), bonne)])
    assert (ici / 'gros.bin').read_bytes() == gros
    with pytest.raises(po.LectureImpossible, match='empreinte différente'):       # déjà là, et de la bonne taille : pas cru pour autant
        po.telecharger(po.Dossier(mini.d), str(ici), [('gros.bin', len(gros), presque(bonne))], a_voir={'gros.bin'})
    (ici / 'gros.bin').write_bytes(b'b' + gros[1:])
    po.telecharger(po.Dossier(mini.d), str(ici), [('gros.bin', len(gros), bonne)], a_voir={'gros.bin'})
    assert (ici / 'gros.bin').read_bytes() == gros


class FauxTemps:
    """Une horloge qui n'avance que quand le programme attend."""
    strftime, localtime = staticmethod(time.strftime), staticmethod(time.localtime)

    def __init__(self):
        self.t, self.pauses = 1000.0, []

    def monotonic(self):
        return self.t

    def time(self):
        return self.t

    def sleep(self, s):
        self.pauses.append(s)
        self.t += s


class FauxDepot:
    """Un dépôt en ligne dont les réponses sont écrites d'avance, la dernière répétée : (code, en-têtes, octets). Rien ne sort de la machine."""

    def __init__(self, monkeypatch, dossier, *reponses):
        monkeypatch.setattr(po, 'EDITIONS', str(dossier))        # là où un refus est retenu
        moi, self.reponses, self.demandes, self.lus, self.temps = self, list(reponses), [], [], FauxTemps()

        class Liaison:
            sock = None

            def request(self, *a, **k):
                moi.demandes.append((moi.temps.t, a[1]))

            def getresponse(self):
                self.status, self.entetes, self.octets = moi.reponses.pop(0) if len(moi.reponses) > 1 else moi.reponses[0]
                return self

            def getheader(self, nom):
                return self.entetes.get(nom)

            def read(self, n=None):
                moi.lus.append(n)
                return self.octets[:n]

            def close(self):
                pass
        monkeypatch.setattr(po, 'time', self.temps)
        self.depot = po.Depot('https://example.org/x')
        self.depot._liaison = lambda u: ({'ici': Liaison()}, 'ici')


BON = (206, {'Content-Range': 'bytes 0-3/10'}, b'abcd')


def test_la_reponse_du_depot_est_lue_avec_une_borne(tmp_path, monkeypatch):
    """Un miroir peut répondre sans fin : la mémoire du PC n'est pas à lui."""
    f = FauxDepot(monkeypatch, tmp_path, (206, {'Content-Range': 'bytes 0-3/10'}, b'a' * 1000))
    with pytest.raises(po.LectureImpossible):
        f.depot.plage('x_00.bin', 0, 4)
    assert f.lus and all(n is not None and n <= 5 for n in f.lus)


def test_des_renvois_sans_fin_s_arretent(tmp_path, monkeypatch):
    f = FauxDepot(monkeypatch, tmp_path, (302, {'Location': '/ailleurs'}, b''))
    with pytest.raises(po.LectureImpossible, match='trop de renvois'):
        f.depot.plage('x_00.bin', 0, 4)
    assert len(f.demandes) <= 10


@pytest.mark.parametrize('code', [429, 503])
def test_le_depot_qui_demande_d_attendre_est_attendu(tmp_path, monkeypatch, code):
    f = FauxDepot(monkeypatch, tmp_path, (code, {'Retry-After': '20'}, b''), BON)
    assert f.depot.plage('x_00.bin', 0, 4) == b'abcd'
    assert len(f.demandes) == 2 and f.demandes[1][0] - f.demandes[0][0] >= 20


def test_une_panne_du_depot_est_reessayee_trois_fois_de_plus_en_plus_tard(tmp_path, monkeypatch):
    f = FauxDepot(monkeypatch, tmp_path, (500, {}, b''))
    with pytest.raises(po.LectureImpossible, match='injoignable'):
        f.depot.plage('x_00.bin', 0, 4)
    ecarts = [b[0] - a[0] for a, b in zip(f.demandes, f.demandes[1:])]
    assert len(ecarts) == 2 and 0.1 <= ecarts[0] < ecarts[1]


@pytest.mark.parametrize('code', [401, 403])
def test_un_refus_du_depot_ne_se_redemande_pas(tmp_path, monkeypatch, code):
    f = FauxDepot(monkeypatch, tmp_path, BON, (code, {}, b''))
    f.depot.plage('x_00.bin', 0, 4)
    with pytest.raises(po.LectureImpossible, match='refuse'):
        f.depot.plage('x_00.bin', 0, 4)
    assert len(f.demandes) == 2


# ---------------------------------------------------------------- lire de loin : ce qui borne une demande
class Compteur:
    """Un dépôt qui rend des zéros et note les plages demandées."""

    def __init__(self):
        self.voulues = []

    def plages(self, voulues):
        self.voulues += voulues
        return [bytes(b - a) for _, a, b in voulues]


@pytest.fixture
def source(mini):
    """La porte d'une édition dont le gros fichier n'est pas là."""
    s = po.Source(mini.d, {1: ('absent.bin', 10_000, 'a' * 64)})
    s.depot = Compteur()
    s.vues[1] = None
    return s


def test_la_limite_compte_ce_qu_on_va_lire(source, monkeypatch):
    monkeypatch.setattr(po, 'LECTURE_MAX', 100)
    source.prevoir([(1, 0, 60)])
    with pytest.raises(po.LectureImpossible, match='lirait plus'):
        source.prevoir([(1, 5000, 60)])
    assert len(source.depot.voulues) == 1


def test_une_liaison_muette_se_coupe():
    for adresse in ('https://example.org/x', 'http://127.0.0.1:1/x'):
        liaisons, cle = po.Depot(adresse)._liaison(urlsplit(adresse))
        assert 0 < liaisons[cle].timeout <= 120


def test_deux_ports_deux_liaisons():
    d = po.Depot('https://example.org/x')
    (a, i), (b, j) = d._liaison(urlsplit('https://example.org:8443/x')), d._liaison(urlsplit('https://example.org:9443/x'))
    assert (a[i].port, b[j].port) == (8443, 9443)


# ---------------------------------------------------------------- installer
def test_une_racine_enorme_n_est_pas_lue(mini, monkeypatch):
    with open(os.path.join(mini.d, 'racine.txt'), 'r+b') as f:
        f.truncate(60_000_000)
    monkeypatch.setattr(po.Dossier, 'plage', lambda *a: pytest.fail('lue'))
    with pytest.raises(po.InstallationImpossible, match='trop grosse'):
        po.installer(mini.d, None, True)


@pytest.fixture
def prise(mini, tmp_path, monkeypatch):
    """Un fichier à prendre dans un dépôt qui note ce qu'on lui demande : (dépôt, dossier d'arrivée, [(nom, taille, empreinte)], les octets)."""
    monkeypatch.setattr(po, 'PLAGE_MAX', 100)
    o = bytes(range(250)) * 4
    with open(os.path.join(mini.d, 'f.bin'), 'wb') as f:
        f.write(o)
    depot, vrai = po.Dossier(mini.d), po.Dossier.plages
    depot.voulues = []
    depot.plages = lambda v: (depot.voulues.extend(v), vrai(depot, v))[1]
    ici = tmp_path / 'ici'
    ici.mkdir()
    return depot, ici, [('f.bin', len(o), hashlib.sha256(o).hexdigest())], o


def test_un_provisoire_trop_long_se_reprend_de_zero(prise):
    depot, ici, voulus, o = prise
    (ici / 'f.bin.recu').write_bytes(o + b'de trop')
    po.telecharger(depot, str(ici), voulus)
    assert depot.voulues[0][1] == 0 and (ici / 'f.bin').read_bytes() == o


def test_un_fichier_coupe_n_est_pas_pris_pour_complet(prise):
    depot, ici, voulus, o = prise
    (ici / 'f.bin').write_bytes(o[:-1])
    po.telecharger(depot, str(ici), voulus)
    assert (ici / 'f.bin').read_bytes() == o


def test_installer_reprend_un_fichier_coupe(mini):
    d = po.installer(mini.d, mini.empreinte, True)
    with open(os.path.join(d, 'x_00.bin'), 'r+b') as f:
        f.truncate(5)
    po.installer(mini.d, mini.empreinte, True)
    with open(os.path.join(d, 'x_00.bin'), 'rb') as f:
        assert f.read() == mini.fichiers['x_00.bin']


def test_un_fichier_recu_est_sur_le_disque_avant_d_etre_nomme(prise, monkeypatch):
    depot, ici, voulus, o = prise
    vus, sync, nommer = [], os.fsync, os.replace
    monkeypatch.setattr(os, 'fsync', lambda f: (vus.append('sync'), sync(f))[1])
    monkeypatch.setattr(os, 'replace', lambda a, b: (vus.append('nom'), nommer(a, b))[1])
    po.telecharger(depot, str(ici), voulus)
    assert vus == ['sync', 'nom']


# ---------------------------------------------------------------- une édition qui se contredit
def test_une_publication_qui_n_est_pas_a_sa_place_arrete_la_reponse():
    G = po.Edition.__new__(po.Edition)
    G._premiers = np.array([10], 'u8')
    blocs = {'par_numero': {0: (np.array([10, 20], 'u8'), np.array([0, 0], 'u4'))}, 'numeros': {0: (np.array([10, 21], 'u8'),)}}
    G.lecteur = SimpleNamespace(tables={'numeros': SimpleNamespace(par_bloc=2)}, lire=lambda l: [{int(b): blocs[t][int(b)] for b in x} for t, x in l])
    assert G.rangs_de([10, 15]).tolist() == [0, -1]              # la première est là, la seconde n'est pas dans le cosmos : ce n'est pas une panne
    with pytest.raises(po.LectureImpossible, match='pas à sa place'):
        G.rangs_de([10, 20])


# ---------------------------------------------------------------- les petits fichiers du moteur
class Pieces:
    """Le lecteur d'une édition qui n'a que ses petits fichiers : {nom: octets}, avec leurs vraies empreintes."""

    def __init__(self, pieces):
        o = list(pieces.values())
        col = lambda x: SimpleNamespace(to_pylist=lambda: list(x))
        self.t = {'pieces': {'nom': col(pieces), 'date': col(['2026-12-24 10:00:00'] * len(o)), 'empreinte': col([hashlib.sha256(x).hexdigest() for x in o]),
                             'octets': col([len(x) for x in o])}, 'pieces_octets': {'octet': np.frombuffer(b''.join(o), 'u1')}}

    def entiere(self, nom):
        return self.t[nom]


def poser_pieces(dossier, pieces):
    x = po.Sens.__new__(po.Sens)
    x.dossier, x.lecteur = str(dossier), Pieces(pieces)
    x._poser()


@pytest.mark.parametrize('dessus', [b'{"a": 2}', b'{"a": 22}'], ids=['même taille', 'autre taille'])
def test_un_petit_fichier_deja_pose_n_est_cru_que_sur_son_empreinte(tmp_path, dessus):
    pieces = {'couches.json': b'{"a": 1}'}
    poser_pieces(tmp_path, pieces)
    f = tmp_path / 'moteur' / 'couches.json'
    f.write_bytes(dessus)
    poser_pieces(tmp_path, pieces)
    assert f.read_bytes() == pieces['couches.json']


@pytest.mark.parametrize('nom', ['a.json/../../../x', 'a.json.exe', '../a.json'])
def test_le_nom_d_un_petit_fichier_se_lit_jusqu_au_bout(tmp_path, nom):
    d = tmp_path / 'edition'
    d.mkdir()
    with pytest.raises(po.LectureImpossible, match='inattendu'):
        poser_pieces(d, {'couches.json': b'{}', nom: b'{}'})
    assert sorted(x.name for x in tmp_path.rglob('*') if x.is_file()) == ['couches.json']


# ---------------------------------------------------------------- rejouer une preuve
REPONSE, EDITION = 'ab' * 16, 'cd' * 16


@pytest.fixture
def juge(monkeypatch):
    """Une édition installée et un moteur qui répondent toujours pareil : on ne regarde que le jugement."""
    import liens_reels as LR
    r = SimpleNamespace(empreinte=EDITION, lots={'socle': 1, 'sens': 2})
    r.d_avant = lambda: [r]
    monkeypatch.setattr(po, 'editions', lambda: ['ici'])
    monkeypatch.setattr(po, 'lire_racine', lambda d: r)
    monkeypatch.setattr(po, 'ouvrir', lambda *a: None)
    monkeypatch.setattr(LR, 'principal', lambda *a: {'preuve': {'reponse': REPONSE}})
    m = ModuleType('moteur')
    m.EDITION, m.valider = os.path.abspath('ici'), lambda d: d
    m.Moteur = lambda **k: SimpleNamespace(edition=SimpleNamespace(donner=lambda v: None), repondre=lambda d: {'preuve': {'reponse': REPONSE}})
    monkeypatch.setitem(sys.modules, 'moteur', m)
    return lambda **k: po.rejouer(json.loads(json.dumps(k)))['verdict']


def test_le_juge_compare_des_empreintes_entieres(juge):
    bonne = {'edition': EDITION, 'demande': ['trouver', 'x'], 'reponse': REPONSE}
    assert juge(**bonne) == 'identique'
    for x in ('', REPONSE[:8], REPONSE[:-1], presque(REPONSE)):
        assert juge(**dict(bonne, reponse=x)) == 'différente'
    assert juge(edition=EDITION, demande=['trouver', 'x']) == 'différente'
    for x in ('', EDITION[:4], EDITION[:-1], presque(EDITION)):
        assert juge(**dict(bonne, edition=x)) == 'impossible'


def test_le_juge_du_moteur_ne_dit_pas_identique_sans_reponse(juge):
    bonne = {'edition': EDITION, 'demande': {'commande': 'chercher'}, 'reponse': REPONSE, 'vecteurs': []}
    assert juge(**bonne) == 'identique'
    assert juge(edition=EDITION, demande={'commande': 'chercher'}, vecteurs=[]) == 'différente'
    for x in (None, '', REPONSE[:8], presque(REPONSE)):
        assert juge(**dict(bonne, reponse=x)) == 'différente'
    for x in ({'commande': 'etat'}, {'commande': 'chercher', 'relire': True}):
        assert juge(**dict(bonne, demande=x)) == 'impossible'


# ---------------------------------------------------------------- verifier
def deux_editions(mini, tmp_path, monkeypatch):
    """Deux éditions installées ; sans numpy ni pyarrow, « verifier » ne relit que l'empreinte des fichiers."""
    ici = [po.installer(mini.d, mini.empreinte, True)]
    ici.append(str(tmp_path / 'installees' / 'seconde'))
    shutil.copytree(ici[0], ici[1])

    def sans_numpy(*a):
        raise ImportError('numpy')
    monkeypatch.setattr(po, 'controler_tout', sans_numpy)
    monkeypatch.setattr(po, 'editions', lambda: ici)
    return ici


@pytest.mark.parametrize('laquelle', [0, 1])
@pytest.mark.parametrize('base', [0, 1])
def test_verifier_voit_un_fichier_abime_sans_numpy_et_dans_chaque_edition(tmp_path, monkeypatch, capsys, laquelle, base):
    monkeypatch.setattr(po, 'EDITIONS', str(tmp_path / 'installees'))
    ici = deux_editions(Mini(tmp_path / 'depot', base), tmp_path, monkeypatch)
    assert po.verifier()
    f = os.path.join(ici[laquelle], 'x_00.bin')
    with open(f, 'r+b') as g:
        o = g.read()
        g.seek(0)
        g.write(bytes([o[0] ^ 1]) + o[1:])
    assert not po.verifier() and 'ABÎMÉE : x_00.bin' in capsys.readouterr().out

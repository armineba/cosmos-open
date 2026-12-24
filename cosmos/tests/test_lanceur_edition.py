# -*- coding: utf-8 -*-
"""Ce qu'une relecture de edition.py et de ciel.py a trouvé (24/12/2026) : un fichier abîmé qui bloque la personne, une petite édition qui remplit la mémoire, une pause qui n'est pas entendue.

Les éditions et le site sont fabriqués par test_lanceur.py : tout reste sur cette machine."""
import json
import os
import shutil
import sqlite3
import threading
import time
import tracemalloc
import types

import pytest

from test_lanceur import NOMS, P, Depot, Fenetre, ciel, ed, fabriquer, grand_monde, grande, juste, monde, ouvrir, petits_morceaux, refusee, sans_agent  # noqa: F401


def empreinte(d):
    return P.empreinte_fichier(os.path.join(d, 'racine.txt'))[:32]


def octets(*f):
    with open(os.path.join(*f), 'rb') as x:
        return x.read()


def poser(o, *f):
    with open(os.path.join(*f), 'wb') as x:
        x.write(o)


# ================================================================ un petit fichier abîmé ne bloque personne
@pytest.mark.parametrize('abimer, seul', [(lambda o: o[:-9] + bytes([o[-9] ^ 1]) + o[-8:], False), (lambda o: bytes(len(o)), False), (lambda o: b'', True), (lambda o: o[:200], True)], ids=['un signe changé', 'que des zéros', 'vide', 'coupée'])
def test_une_racine_abimee_se_reprend(tmp_path, juste, petits_morceaux, abimer, seul):  # noqa: F811
    """Avec l'empreinte attendue, comme en ligne. seul : portable.py la complète de lui-même ; sinon un bouton la remplace, et les fichiers encore bons ne sont pas redemandés."""
    with Depot(juste) as d:
        L = ouvrir(tmp_path, d.adresse, empreinte(juste), jusque=('pret',))
        ici = os.path.join(L.editions, 'petite')
        L.rendre_les_fichiers()
        poser(abimer(octets(ici, 'racine.txt')), ici, 'racine.txt')
        d.demandes.clear()
        L.preparer()
        if not seul:
            assert (L.etat['cosmos']['phase'], L.etat['cosmos']['code'], L.etat['cosmos']['abime']) == ('refus', 'deja', True)
            L.reparer()
            assert os.path.exists(os.path.join(ici, 'racine.txt.ecarte'))
        assert L.etat['cosmos']['phase'] == 'pret' and octets(ici, 'racine.txt') == octets(juste, 'racine.txt')
        assert {n for n, _ in d.demandes} <= {'racine.txt', 'titres_00.bin', 'numeros_00.bin', 'reperes_00.bin', 'directions_00.bin'}      # et le ciel, qui lit de loin


@pytest.mark.parametrize('connue', [True, False])
def test_une_autre_edition_du_meme_nom_se_remplace(tmp_path, juste, petits_morceaux, connue):  # noqa: F811
    """Un seul clic, même si des fichiers de l'ancienne ont la même taille que ceux de la nouvelle ; rien n'est effacé. Sans empreinte connue aussi : l'ancienne racine ne se juge pas elle-même."""
    neuve = fabriquer(tmp_path / 'neuve', monde(graine=2))
    with Depot(juste) as d, Depot(neuve) as n:
        L = ouvrir(tmp_path, d.adresse, jusque=('pret',))
        ici = os.path.join(L.editions, 'petite')
        L.origine, L.empreinte = n.adresse, empreinte(neuve) if connue else None
        L.preparer(recharger=True)
        assert L.etat['cosmos']['code'] == 'deja'
        L.reparer()
        assert L.etat['cosmos']['phase'] == 'pret' and L.etat['cosmos']['empreinte'] == empreinte(neuve) and octets(ici, 'racine.txt.ecarte') == octets(juste, 'racine.txt')
        assert json.loads(octets(ici, 'origine.json')) == {'adresse': n.adresse}


def test_ecarter_garde_ce_qui_est_bon(tmp_path, juste):  # noqa: F811
    """Une racine fausse ne juge pas les autres fichiers : elle seule est mise de côté."""
    d = fabriquer(tmp_path / 'e', monde())
    assert ed.ecarter(d) == ed.ecarter(d, empreinte(d)) == []
    poser(octets(d, 'publications_00.bin')[:-1] + b'x', d, 'publications_00.bin')
    assert ed.ecarter(d, 'ab' * 16) == ['racine.txt'] and os.path.exists(os.path.join(d, 'publications_00.bin'))
    os.replace(os.path.join(d, 'racine.txt.ecarte'), os.path.join(d, 'racine.txt'))
    assert ed.ecarter(d) == ['publications_00.bin'] and not os.path.exists(os.path.join(d, 'publications_00.bin'))
    for i in (b'deux', b'trois'):                              # une seconde panne ne recouvre pas ce que la première a mis de côté
        poser(i, d, 'publications_00.bin')
        assert ed.ecarter(d) == ['publications_00.bin']
    assert [octets(d, 'publications_00.bin' + x)[-5:] for x in ('.2.ecarte', '.3.ecarte')] == [b'deux', b'trois'] and octets(d, 'publications_00.bin.ecarte')[-1:] == b'x'


@pytest.mark.parametrize('abime', [b'', b'{"adresse": ', b'[]', b'{"autre": 1}', b'{"adresse": "http://exemple.org/"}', b'\xff\xfe', b'{"adresse": "http://127.0.0.1:9/"}'])
def test_l_adresse_d_origine_se_refait(tmp_path, juste, petits_morceaux, abime):  # noqa: F811
    """Vide, coupée, refusée, ou celle d'un site qui a changé : le lanceur sait d'où vient le cosmos, et la refait sans rien demander."""
    with Depot(juste) as d:
        L = ouvrir(tmp_path, d.adresse, jusque=('pret',))
        ici = os.path.join(L.editions, 'petite')
        L.rendre_les_fichiers()
        poser(abime, ici, 'origine.json')
        L.preparer()
        assert L.etat['cosmos']['phase'] == 'pret' and json.loads(octets(ici, 'origine.json')) == {'adresse': d.adresse} and L.ciel.texte(3)


def test_sans_site_connu_l_ecran_ne_promet_rien(tmp_path, juste):  # noqa: F811
    L = ouvrir(tmp_path, juste, jusque=('pret',))
    L.rendre_les_fichiers()
    L.origine = None
    poser(b'cosmos-edition 2\nnon', L.editions, 'petite', 'racine.txt')
    L.preparer()
    assert (L.etat['cosmos']['phase'], L.etat['cosmos']['code'], L.etat['cosmos']['abime']) == ('refus', 'illisible', False)
    poser(b'', L.editions, 'petite', 'origine.json')
    with pytest.raises(ed.Refus):
        ed.Lecteur(os.path.join(L.editions, 'petite'), ed.controler(juste))


# ================================================================ ce qui vient du site est comparé avant d'être lu
def test_la_racine_est_comparee_avant_d_etre_lue(tmp_path, juste, monkeypatch, petits_morceaux):  # noqa: F811
    """Une racine piégée, d'un mégaoctet et demi, occupait quatre secondes avant d'être refusée."""
    lues, vraie = [], P.Racine
    monkeypatch.setattr(P, 'Racine', lambda o: lues.append(P.empreinte(o)) or vraie(o))
    with Depot(juste) as d:
        refusee(tmp_path, d.adresse, 'autre', empreinte='0' * 32)
        with pytest.raises(ed.Refus) as e:
            ed.controler(juste, '0' * 32)
        assert e.value.code == 'autre' and lues == []
        assert ouvrir(tmp_path / 'b', d.adresse, empreinte(juste), jusque=('pret',)) and set(lues) == {empreinte(juste)}


@pytest.mark.parametrize('de_loin', [False, True])
@pytest.mark.parametrize('ligne', ['arrêt demandé', 'il faut . Go, il reste . Go', 'il faut 9999 Go, il reste 0.1 Go', 'dépôt injoignable', 'une autre édition « petite » est déjà là', 'No space left'])
def test_une_edition_ne_choisit_pas_la_panne_affichee(tmp_path, petits_morceaux, ligne, de_loin):  # noqa: F811
    d = fabriquer(tmp_path / 'e', monde(), changer=lambda q, x: x + ligne.encode() + b'\n' if q == ('racine',) else x)
    with Depot(d) as site:
        assert 'faut' not in refusee(tmp_path, site.adresse if de_loin else d, 'illisible')
    with pytest.raises(ed.Refus) as e:
        ed.controler(d)
    assert e.value.code == 'illisible'


@pytest.mark.parametrize('sans', ['pieces', 'pieces_octets', 'themes', 'directions'])
def test_une_edition_sans_de_quoi_dessiner_ouvre_les_sujets(tmp_path, sans):
    """FORMAT.md admet une édition qui n'a que son socle : elle est juste, et la carte montre les sujets du wiki."""
    with Fenetre(ouvrir(tmp_path, fabriquer(tmp_path / 'e', {k: v for k, v in monde().items() if k != sans}))) as f:
        assert f.L.etat['cosmos']['phase'] == 'pret' and f.L.etat['cosmos']['ciel'] is False and json.loads(f.carte('tuiles/carte.json')[1])['vide'] is True


# ================================================================ la mémoire
@pytest.mark.parametrize('champ', [2, 3])
def test_un_nom_geant_est_coupe(tmp_path, champ):
    """Une édition de 27 Ko faisait monter 1,2 Go : le nom d'un champ n'avait pas de longueur au plus, et chaque signe caché s'écrit en six."""
    t = monde()
    t['themes'][3][champ][:] = [b'\x01' * 3_000_000 + b'a', b'abc' * 1_000_000]
    with Fenetre(ouvrir(tmp_path, fabriquer(tmp_path / 'e', t))) as f:
        o = f.carte('tuiles/etiquettes.json')[1]
        assert len(o) < 2000 and max(len(e['nom']) for e in json.loads(o)) == 200


def test_un_titre_geant_est_coupe_avant_d_etre_decoupe(tmp_path):
    """Le format permet un titre de 30 Mo. En faire une liste de mots prenait plus de vingt fois sa taille, à chaque passage de la souris."""
    t = monde()
    t['titres'][3][0][:] = [b'ab ' * 1_000_000, 'Prix \u202egro.elpmexe\u202c du vent'.encode()] + [b'Sage'] * 298
    with Fenetre(ouvrir(tmp_path, fabriquer(tmp_path / 'e', t))) as f:
        c = f.L.ciel
        place = {rang: c.ordre.index(i) for i, rang in enumerate(c.rangs) if rang < 2}
        tracemalloc.start()
        lu = c.texte(place[0])
        haut = tracemalloc.get_traced_memory()[1]
        tracemalloc.stop()
        assert len(lu) == 2048 and lu.startswith(b'ab ab ab') and haut < 20_000_000, haut
        assert '\u202e' not in c.texte(place[1]).decode() and c.texte(place[1]).decode().startswith('Prix gro.elpmexe')


def test_les_noms_de_la_liste_aussi(tmp_path, grande):  # noqa: F811
    with Fenetre(ouvrir(tmp_path, fabriquer(tmp_path / 'e', grand_monde(noms=[dict(NOMS[0], nom='\x01' * 50 + 'b' * 100_000)])))) as f:
        assert json.loads(f.carte('tuiles/etiquettes.json')[1])[0]['nom'] == 'b' * 150


def test_un_bloc_trop_gros_n_est_pas_lu(tmp_path):
    d = fabriquer(tmp_path / 'e', monde(), changer=lambda q, x: x + bytes(5000) if q == ('bloc', 'numeros', 3) else x)
    L = ed.Lecteur(d, ed.controler(d))
    vus, vrai = [], L.source.lire
    L.source.lire = lambda *a: vus.append(a[2]) or vrai(*a)
    with pytest.raises(ed.Refus) as e:
        L.bloc('numeros', 3)
    assert e.value.code == 'illisible' and 'trop gros' in e.value.detail and max(vus) < 5000


# ================================================================ lire de loin
def test_lire_beaucoup_de_titres_n_est_pas_une_panne(tmp_path, juste, petits_morceaux, monkeypatch):  # noqa: F811
    """La limite de portable.py vaut pour une demande, pas pour toute une séance : au-delà, tout le cosmos passait en panne."""
    with Depot(juste) as d:
        L = ouvrir(tmp_path, d.adresse, jusque=('pret',))
        monkeypatch.setattr(P, 'LECTURE_MAX', 3000)
        assert len({L.ciel.texte(k) for k in range(300)}) > 280 and d.servis > 6000


def test_un_titre_deja_venu_n_est_pas_redemande(tmp_path, juste, petits_morceaux, monkeypatch):  # noqa: F811
    """Chaque titre est lu dans un fil à lui : le cache de portable.py, ouvert pour un seul fil, était abandonné dès le deuxième."""
    monkeypatch.setattr(ed, 'GARDE_MAX', 0)
    with Depot(juste) as d:
        L = ouvrir(tmp_path, d.adresse, jusque=('pret',))
        s, lus = L.ciel.lecteur.source, []

        def dans_un_fil(k):
            f = threading.Thread(target=lambda: lus.append(L.ciel.texte(k)))
            f.start()
            f.join()
        vagues, vraies = [], s.depot.plages
        s.depot.plages = lambda v: vagues.append(v) or vraies(v)
        for k in range(300):
            dans_un_fil(k)
        avant = len(vagues)
        for k in range(300):
            dans_un_fil(k)
        assert len(lus) == 600 and lus[:300] == lus[300:] and len(vagues) == avant <= 40


def test_les_quatre_blocs_d_un_titre_viennent_ensemble(tmp_path, juste):  # noqa: F811
    """Dans une petite édition, trois des quatre sont déjà là : ici, tous sont restés au loin, comme dans une grande."""
    with Depot(juste) as d:
        L = ouvrir(tmp_path, d.adresse, jusque=('pret',))
        ici, loin, dit = os.path.join(L.editions, 'petite'), tmp_path / 'loin', L.ciel.texte(40)
        loin.mkdir()
        for n in ('racine.txt', 'origine.json', 'table_socle.bin'):
            poser(octets(ici, n), str(loin), n)
        L.ciel.lecteur.fermer()
        l = L.ciel.lecteur = ed.Lecteur(str(loin), L.ciel.lecteur.racine)
        vagues, vraies = [], l.source.depot.plages
        l.source.depot.plages = lambda v: vagues.append(len(v)) or vraies(v)
        assert L.ciel.texte(40) == dit and vagues == [4]
        l.fermer()


def test_les_colonnes_viennent_par_paquets(tmp_path, juste, petits_morceaux):  # noqa: F811
    """Cinquante blocs demandés un à un, c'était cinquante allers-retours."""
    with Depot(juste) as d:
        L = ouvrir(tmp_path, d.adresse, jusque=('pret',))
        dossier = os.path.join(L.editions, 'petite')
        x = ed.Lecteur(dossier, ed.controler(dossier))
        vagues, x.source.cache.lire = [], lambda *a: None
        vraies, x.source.depot.plages = x.source.depot.plages, lambda v: vagues.append(v) or vraies(v)
        assert len(x.colonnes('numeros')['numero']) == 300 and x.tables['numeros'].blocs == 19 and len(vagues) == 1


def test_un_titre_illisible_se_dit_sans_trace(tmp_path, capfd):
    """Un champ absent coupait la connexion, et la console recevait les chemins de la machine."""
    t = monde()
    t['publications'][2][1] = 'autres:u32'
    with Fenetre(ouvrir(tmp_path, fabriquer(tmp_path / 'e', t))) as f:
        assert f.carte('tuiles/oa/textes.bin', Range='bytes=0-2047')[0] == 500 and f.L.etat['cosmos']['code'] == 'illisible'
    assert capfd.readouterr().err == ''


def test_reessayer_pendant_un_titre_n_abime_rien(tmp_path, juste):  # noqa: F811
    """L'édition se ferme pour se rouvrir : le titre qui se lisait est redemandé plus tard, et l'écran ne dit pas qu'elle est abîmée."""
    with Fenetre(ouvrir(tmp_path, juste)) as f:
        f.L.ciel.lecteur.fermer()
        assert f.carte('tuiles/oa/textes.bin', Range='bytes=0-2047')[0] == 503 and f.L.etat['cosmos']['phase'] == 'pret'
        ancien = f.L.ciel
        f.L.preparer()
        vrai, ancien.texte = ancien.texte, lambda k: (_ for _ in ()).throw(ed.Refus('illisible', 'trop tard'))
        neuf, f.L.ciel = f.L.ciel, ancien
        ancien.texte = lambda k: setattr(f.L, 'ciel', neuf) or (_ for _ in ()).throw(ed.Refus('illisible', 'trop tard'))
        assert f.carte('tuiles/oa/textes.bin', Range='bytes=0-2047')[0] == 500 and f.L.etat['cosmos']['phase'] == 'pret'


def test_une_edition_fermee_se_deplace(tmp_path, juste, petits_morceaux):  # noqa: F811
    """Un cache resté ouvert empêchait Windows de déplacer le dossier."""
    with Depot(juste) as d:
        L = ouvrir(tmp_path, d.adresse, jusque=('pret',))
        c = L.ciel
        assert c.texte(1) and os.path.exists(os.path.join(L.editions, 'petite', 'cache.sqlite'))
        L.rendre_les_fichiers()
        os.rename(os.path.join(L.editions, 'petite'), os.path.join(L.editions, 'ailleurs'))
        assert c.lecteur.ferme


@pytest.mark.skipif(not ed.COMPARE, reason='ce portable.py range un bloc avant de le comparer')
def test_un_bloc_faux_n_entre_pas_dans_le_cache(tmp_path, juste, petits_morceaux):  # noqa: F811
    """Un site qui ment le temps d'une lecture ne doit pas laisser ses mensonges sur le disque : chacun serait redemandé, un par un, à la lecture suivante (relecture « miroir menteur », 24/12/2026)."""
    chez_lui = tmp_path / 'site'
    shutil.copytree(juste, chez_lui)
    bons = {f: (chez_lui / f).read_bytes() for f in os.listdir(chez_lui)}
    with Depot(str(chez_lui)) as d:
        L = ouvrir(tmp_path, d.adresse, jusque=('pret',))
        ici = os.path.join(L.editions, 'petite')
        loin = [f for f in bons if f.endswith('.bin') and not os.path.exists(os.path.join(ici, f))]
        for f in loin:
            (chez_lui / f).write_bytes(bytes(x ^ 1 for x in bons[f]))
        with pytest.raises(ed.Refus) as e:
            L.ciel.texte(1)
        assert e.value.code == 'empreinte'
        for f in loin:
            (chez_lui / f).write_bytes(bons[f])
        assert L.ciel.texte(1).strip()
        noms = {k: x[0] for k, x in L.ciel.lecteur.racine.fichiers.items()}
        L.rendre_les_fichiers()
        b = sqlite3.connect(os.path.join(ici, 'cache.sqlite'))
        gardes = b.execute('SELECT fichier, debut, octets FROM blocs').fetchall()
        b.close()
        assert gardes and all(bons[noms[f]][a:a + len(o)] == o for f, a, o in gardes)


# ================================================================ attendre, et s'arrêter quand on le demande
@pytest.mark.skipif(not hasattr(P, 'Verrou'), reason='ce portable.py date ses verrous au lieu de les tenir')
def test_un_verrou_tenu_par_un_autre(tmp_path, juste):  # noqa: F811
    """L'écran dit qu'on attend un autre programme, la pause est entendue, et son verrou reste à lui. Celui d'un programme mort ne retient personne."""
    with Depot(juste) as d:
        L = ouvrir(tmp_path, d.adresse, jusque=None)
        ici = os.path.join(L.editions, 'petite')
        os.makedirs(ici)
        v = os.path.join(ici, 'publications_00.bin.verrou')
        tenu = P.Verrou(v)
        assert tenu.prendre()
        f = threading.Thread(target=L.preparer, daemon=True)
        f.start()
        fin = time.time() + 20
        while not L.etat['cosmos'].get('attente') and time.time() < fin:
            time.sleep(0.05)
        assert L.etat['cosmos'].get('attente') is True
        t0 = time.time()
        L.pause.set()
        f.join(20)
        assert L.etat['cosmos'] == {'phase': 'pause'} and time.time() - t0 < 5 and os.path.exists(v)
        tenu.rendre()
        poser(b'', v)
        t0 = time.time()
        L.preparer()
        assert L.etat['cosmos']['phase'] == 'pret' and time.time() - t0 < 10


@pytest.mark.skipif(hasattr(P, 'Verrou'), reason='ce portable.py tient ses verrous au lieu de les dater')
def test_un_verrou_reste_la(tmp_path, juste):  # noqa: F811
    """Un lanceur coupé net laisse un verrou. On attend deux minutes au plus, l'écran le dit, et la pause est entendue. Daté du futur, il ne serait jamais tombé."""
    with Depot(juste) as d:
        L = ouvrir(tmp_path, d.adresse, jusque=None)
        ici = os.path.join(L.editions, 'petite')
        os.makedirs(ici)
        v = os.path.join(ici, 'publications_00.bin.verrou')
        poser(b'', v)
        os.utime(v, (time.time() + 3600,) * 2)
        f = threading.Thread(target=L.preparer, daemon=True)
        f.start()
        fin = time.time() + 20
        while not L.etat['cosmos'].get('attente') and time.time() < fin:
            time.sleep(0.05)
        assert L.etat['cosmos']['attente'] is True and os.path.getmtime(v) < time.time() + 5
        t0 = time.time()
        L.pause.set()
        f.join(20)
        assert L.etat['cosmos'] == {'phase': 'pause'} and time.time() - t0 < 5 and os.path.exists(v)


def test_relire_ce_qui_est_la_n_est_pas_attendre_un_autre(tmp_path, monkeypatch):
    """portable.py redit le même nombre toutes les cinq secondes pendant qu'il relit des fichiers déjà là, et deux fois par seconde quand il attend un autre programme."""
    h, dits = [0.0], []

    def installer(origine, voulue, tout, suivi):
        for pas, la in [(5.5, 10)] * 9 + [(0.5, 10)] * 9 + [(0.5, 11)]:
            h[0] += pas
            suivi(la, 20)
        return 'fini'
    monkeypatch.setattr(ed, 'time', types.SimpleNamespace(monotonic=lambda: h[0], time=time.time))
    monkeypatch.setattr(P, 'installer', installer)
    assert ed.charger(str(tmp_path), str(tmp_path / 'e'), lambda fait, total, attente: dits.append(attente)) == 'fini'
    assert not any(dits[:10]) and dits[17] and not dits[18]


@pytest.mark.parametrize('jusqua, nombres', [(1798114000, {'jusqua': 1798114000}), (None, {}), (-1, {}), (1e300, {}), (True, {}), ('demain', {})])
def test_un_refus_garde_l_heure_ou_l_on_peut_redemander(jusqua, nombres):
    for texte, code in (('le dépôt demande d\'attendre (429)', 'attendre'), ('le dépôt refuse racine.txt (réponse 403)', 'depot')):
        e = P.InstallationImpossible('panne', texte)
        e.jusqua = jusqua
        for r in (ed.refus(e), ed.refus(SystemExit(json.dumps({'erreur': texte, 'jusqua': jusqua})))):
            assert (r.code, r.nombres, r.detail) == (code, nombres, texte)


def test_la_pause_est_entendue_pendant_l_ouverture(tmp_path, juste, monkeypatch):  # noqa: F811
    L = ouvrir(tmp_path, juste, jusque=None)
    vrai = L.poser
    monkeypatch.setattr(L, 'poser', lambda *a, **k: vrai(*a, **k) or (L.pause.set() if k.get('phase') == 'ouverture' else None))
    L.preparer()
    assert L.etat['cosmos'] == {'phase': 'pause'} and L.ciel is None


def test_ce_qui_etait_deja_la_ne_compte_pas_dans_le_debit(tmp_path, juste, petits_morceaux, monkeypatch):  # noqa: F811
    """Après une reprise, le temps annoncé serait bien trop court. L'horloge de l'essai avance d'une seconde à chaque regard."""
    with Depot(juste) as d:
        L = ouvrir(tmp_path, d.adresse, jusque=('pret',))
        ici, vus, vrai, h = os.path.join(L.editions, 'petite'), [], L.poser, [0.0]
        L.rendre_les_fichiers()
        os.remove(os.path.join(ici, 'racine.txt'))
        os.remove(os.path.join(ici, 'pieces_octets_00.bin'))
        monkeypatch.setattr(L, 'poser', lambda *a, **k: vus.append(k) or vrai(*a, **k))
        monkeypatch.setattr(P.time, 'monotonic', lambda: h.__setitem__(0, h[0] + 1) or h[0])
        L.preparer()
        charge = vus[:[k.get('phase') for k in vus].index('controle')]
        manque = P.Racine(octets(juste, 'racine.txt')).fichiers
        manque = next(taille for nom, taille, _ in manque.values() if nom == 'pieces_octets_00.bin')
        assert L.etat['cosmos']['phase'] == 'pret' and charge[-1]['fait'] == next(k['total'] for k in charge if k.get('total')) and all((k.get('debit') or 0) <= manque for k in charge)


@pytest.mark.parametrize('texte', [r"\\?\UNC\serveur\jeanne\x.bin", r"[WinError 5] '\\\\?\\UNC\\serveur\\jeanne martin\\x.bin'", 'file:///home/jeanne/x.bin'])
def test_aucun_chemin_dans_une_panne(texte):
    assert 'jeanne' not in ed.sans_chemin(texte) and ed.sans_chemin(texte).rstrip("'").endswith('…/x.bin')


def test_un_dossier_dit_de_pres_n_est_pas_montre(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    c = refusee(tmp_path, 'Jeanne Martin')
    assert c['code'] == 'incomplete' and 'Jeanne' not in c['detail']

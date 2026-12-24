# -*- coding: utf-8 -*-
"""Un calcul se rejoue ailleurs et rend la même chose : les programmes de donnees/rejeu.rs, avec la valeur et le nombre de pas relevés une fois (rejeu_reference.json),
sont refaits ici. Même rustc et même bibliothèque : mêmes valeurs, mêmes pas, sous Windows comme sous Linux. Ceux qui lisent le cosmos (« cosmos:: ») reçoivent la fausse édition de
edition_essai.py ; leurs lectures comptent dans la valeur, et leur preuve entière est comparée.

    python cosmos/tests/test_rejeu_rust.py --refaire          # après un changement de la bibliothèque ou des programmes : écrit la référence
    python cosmos/tests/test_rejeu_rust.py mesure.json        # la même chose dans un autre fichier, pour comparer deux machines"""
import hashlib
import json
import os
import re
import sys

import pytest

pytest.importorskip('wasmtime')

ICI = os.path.dirname(os.path.abspath(__file__))
NOYAU = os.path.join(os.path.dirname(ICI), 'noyau')
sys.path[:0] = [os.path.join(NOYAU, 'rust'), NOYAU, ICI]

import abaisser
import pont
import rust_noyau as R
from edition_essai import Edition

DONNEES = os.path.join(ICI, 'donnees')
REFERENCE = os.path.join(DONNEES, 'rejeu_reference.json')
PAS, MEMOIRE = 10 ** 9, 256 << 20


def programmes():
    """-> {nom: (source, fonction, arguments)}"""
    with open(os.path.join(DONNEES, 'rejeu.rs'), encoding='utf-8') as f:
        l = re.split(r'^//// (\w+) : (\w+) (.*)\n', f.read(), flags=re.M)
    return {l[k]: (l[k + 3], l[k + 1], json.loads(l[k + 2])) for k in range(1, len(l), 4)}


def court(*octets):
    return hashlib.sha256(b'\0'.join(octets)).hexdigest()[:16]


def sections(module):
    """{n° de section wasm: empreinte} : quand deux machines ne font pas le même module, dit où (10 : le code, 11 : les textes et les tables)."""
    r, k = {}, 8
    while k < len(module):
        n, fin = abaisser.lire_leb(module, k + 1)
        r[str(module[k])] = court(module[fin:fin + n])
        k = fin + n
    return r


def rejouer(source, fonction, args):
    cosmos = 'cosmos::' in source
    m = R.compiler(source, cosmos=cosmos)
    r = m.appeler(fonction, args, pas=PAS if args else 10 ** 7, memoire=MEMOIRE, hote=Edition() if cosmos else None)
    dit = [r.octets or b'', *(str(x).encode() for x in (r.erreur, r.ligne, r.texte, r.journal, r.modifies))]
    if cosmos:
        dit.append(pont.texte_des_lectures(r.lectures).encode())
    return {'valeur': court(*dit), 'pas': r.pas, 'module': sections(m.octets), **({'preuve': r.preuve} if cosmos else {})}


def bibliotheque():
    """{fichier: empreinte} de la bibliothèque de Rust pour le noyau, telle qu'elle est ici."""
    d = os.path.join(R.RUST, 'sysroot64', 'lib', 'rustlib')
    r = {}
    for d, _, fichiers in os.walk(d):
        for x in fichiers:
            with open(os.path.join(d, x), 'rb') as f:
                r[x] = court(f.read())
    return dict(sorted(r.items()))


def version():
    return re.search('^rustc (.*)$', R.outils()[2], re.M)[1]


try:
    R.outils()
    MANQUE = ''
except R.RustAbsent as e:
    MANQUE = str(e)
if os.path.exists(REFERENCE):
    with open(REFERENCE, encoding='utf-8') as _f:
        ATTENDU = json.load(_f)
    if not MANQUE and version() != ATTENDU['rustc']:
        MANQUE = 'la référence est faite avec rustc %s, cette machine a %s' % (ATTENDU['rustc'], version())
elif __name__ != '__main__':
    raise FileNotFoundError(REFERENCE)
pytestmark = pytest.mark.skipif(bool(MANQUE), reason=MANQUE or 'prêt')


@pytest.mark.parametrize('nom', list(programmes()))
def test_rejeu(nom):
    vu, voulu = rejouer(*programmes()[nom]), ATTENDU['programmes'][nom]
    if (vu['valeur'], vu['pas']) != (voulu['valeur'], voulu['pas']):
        ici = bibliotheque()
        pytest.fail('%s : %s ; pas %d, %d attendus ; module : %s ; bibliothèque : %s' % (
            nom, 'même valeur' if vu['valeur'] == voulu['valeur'] else 'VALEUR DIFFÉRENTE', vu['pas'], voulu['pas'],
            'le même' if vu['module'] == voulu['module'] else 'sections différentes %s' % sorted(k for k in voulu['module'] if vu['module'].get(k) != voulu['module'][k]),
            'la même' if ici == ATTENDU['bibliotheque'] else '%d fichiers différents sur %d ; la refaire, ou refaire la référence si elle a changé exprès' % (
                sum(ici[k] != ATTENDU['bibliotheque'].get(k) for k in ici), len(ici))))
    if 'preuve' in voulu:
        assert pont.differences(voulu['preuve'], vu['preuve']) == []


def test_meme_bibliotheque():
    """La bibliothèque faite ici est, au bit près, celle de la référence."""
    ici = bibliotheque()
    assert {k: v for k, v in ici.items() if ATTENDU['bibliotheque'].get(k) != v} == {}


def test_programmes_et_reference():
    assert set(programmes()) == set(ATTENDU['programmes']) and len(ATTENDU['programmes']) >= 30


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    if len(sys.argv) != 2 or MANQUE and '--refaire' not in sys.argv:
        raise SystemExit(__doc__ if len(sys.argv) != 2 else MANQUE)
    but = REFERENCE if sys.argv[1] == '--refaire' else sys.argv[1]
    tout = {'rustc': version(), 'systeme': sys.platform, 'marque': R.marque(), 'bibliotheque': bibliotheque(), 'programmes': {n: rejouer(*p) for n, p in programmes().items()}}
    with open(but, 'w', encoding='utf-8', newline='\n') as f:
        json.dump(tout, f, indent=1, ensure_ascii=False)
        f.write('\n')
    print('%d programmes écrits dans %s ; marque %s' % (len(tout['programmes']), but, tout['marque']))

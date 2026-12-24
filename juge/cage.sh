#!/bin/bash
# La cage où la machine de contrôle refait le calcul d'un inconnu.   sudo bash juge/cage.sh COMMANDE…        (Linux, avec les droits d'administrateur ; essayer la cage seule : sudo bash juge/cage.sh true)
#
# Le programme d'un inconnu est lu par rustc avant de tourner dans le bac à sable, et rustc sait lire un fichier de la machine (« include_str! »). Le bac refuse ce qu'il voit ; ici, il n'y a rien à lire.
# Ce que la commande voit, et rien d'autre :
#   /jeu     préparé par la tâche avant : le code, le registre, le ticket, Rust, Python. Elle n'écrit que dans /jeu/sortie, /jeu/tmp, /jeu/rust/tmp et /jeu/rust/enveloppes ;
#   /usr     les programmes du système, en lecture ; /proc, celui de la cage seulement ; quatre fichiers de /dev.
# Ce qu'elle ne voit pas : /home, donc le dossier de la tâche, son dossier temporaire (RUNNER_TEMP), le fichier d'événement, les fichiers de GITHUB_ENV et de GITHUB_OUTPUT, et le programme de GitHub qui
# tient le jeton ; /etc, /run, /var ; le réseau ; les autres programmes de la machine ; les variables de la tâche. Elle tourne sous « nobody », et ne peut pas reprendre de droits.
# Une seule de ces choses manque ? La sonde le voit, et rien n'est lancé : le verdict reste « pas refait ». Ce que la commande écrit à l'écran est jeté : le journal d'une tâche est public.
#
# Essayée sur une machine de GitHub le 24/12/2026 : elle tient, et un petit programme à nous y a rendu la bonne réponse.
set -euo pipefail
JEU=/jeu
ECRIT="sortie tmp rust/tmp rust/enveloppes"

if [ "${1:-}" != --dedans ]; then
    [ "$(id -u)" = 0 ] || { echo "cage : il faut les droits d'administrateur" >&2; exit 9; }
    for x in $ECRIT; do mkdir -p "$JEU/$x"; chown 65534:65534 "$JEU/$x"; done
    RACINE=$(mktemp -d)
    exec unshare --mount --net --ipc --uts --pid --fork --kill-child bash "$0" --dedans "$RACINE" "$@"
fi

R=$2; shift 2
mount --make-rprivate /
mount -t tmpfs -o size=1m,mode=755,nosuid,nodev cage "$R"
mkdir "$R"/{usr,etc,proc,dev,tmp,jeu}
montrer() { mount --bind "$1" "$2"; mount -o "remount,bind,nosuid,nodev,$3" "$2"; }
montrer /usr "$R/usr" ro
for x in bin sbin lib lib32 lib64 libx32; do
    if [ -L "/$x" ]; then cp -P "/$x" "$R/$x"; elif [ -d "/$x" ]; then mkdir "$R/$x"; montrer "/$x" "$R/$x" ro; fi
done
[ ! -f /etc/ld.so.cache ] || cp /etc/ld.so.cache "$R/etc/"
montrer "$JEU" "$R/jeu" ro
for x in $ECRIT; do montrer "$JEU/$x" "$R/jeu/$x" rw; done
montrer "$JEU/tmp" "$R/tmp" rw
for x in null zero random urandom; do : > "$R/dev/$x"; mount --bind "/dev/$x" "$R/dev/$x"; done
mount -t proc -o nosuid,nodev,noexec proc "$R/proc"
mount -o remount,ro,nosuid,nodev "$R"
umask 022

# Ce que l'appelant avait ouvert (un fichier, un dossier) le suivrait dans la cage, et un dossier ouvert dehors en fait sortir : tout est fermé, sauf les trois premiers. « sudo » le fait déjà ; pas les autres.
dans() (
    for d in /proc/self/fd/*; do d=${d##*/}; [ "$d" -le 2 ] || eval "exec $d>&-"; done
    exec chroot "$R" /usr/bin/setpriv --reuid 65534 --regid 65534 --clear-groups --inh-caps=-all --ambient-caps=-all --bounding-set=-all --no-new-privs \
        /usr/bin/env -i HOME=/jeu/tmp TMPDIR=/jeu/tmp PATH=/jeu/venv/bin:/jeu/rustc:/usr/bin:/bin LANG=C.UTF-8 PYTHONDONTWRITEBYTECODE=1 COSMOS_RUST=/jeu/rust "$@"
)

dans /usr/bin/python3 -I - <<'SONDE' || { echo "cage : elle ne tient pas ici, rien n'est lancé" >&2; exit 9; }
import os, socket, sys
fautes = ['%s se voit' % x for x in ('/home', '/root', '/run', '/var', '/github', '/etc/passwd') if os.path.lexists(x)]
fautes += ['%s est de trop' % x for x in sorted(set(os.listdir('/')) - {'usr', 'etc', 'proc', 'dev', 'tmp', 'jeu', 'bin', 'sbin', 'lib', 'lib32', 'lib64', 'libx32'})]
if 0 in (os.getuid(), os.geteuid(), os.getgid(), os.getegid()) or os.getgroups():
    fautes.append('des droits restent')
with open('/proc/self/status') as f:
    etat = dict(l.rstrip('\n').split(':', 1) for l in f if ':' in l)
if any(int(etat[x], 16) for x in ('CapInh', 'CapPrm', 'CapEff', 'CapBnd', 'CapAmb')) or etat['NoNewPrivs'].strip() != '1':
    fautes.append('des droits peuvent revenir')
with open('/proc/net/dev') as f:
    if [l for l in f.readlines()[2:] if l.split(':')[0].strip() != 'lo']:
        fautes.append('il y a un réseau')
try:
    socket.create_connection(('1.1.1.1', 53), 2).close()
    fautes.append('le réseau répond')
except OSError:
    pass
if len([x for x in os.listdir('/proc') if x.isdigit()]) > 3:
    fautes.append('d\'autres programmes se voient')
for x in os.listdir('/proc/self/fd'):
    try:
        os.fstat(int(x))
    except OSError:                                           # celui qui vient de lire cette liste
        continue
    if int(x) > 2:
        fautes.append('un fichier de dehors est resté ouvert (%s)' % x)
fautes += ['%s n\'est pas en lecture seule' % x for x in ('/', '/usr', '/jeu') if not os.statvfs(x).f_flag & os.ST_RDONLY]
fautes += ['%s laisse un programme prendre des droits' % x for x in ('/', '/usr', '/jeu', '/jeu/sortie', '/jeu/tmp', '/tmp', '/proc') if not os.statvfs(x).f_flag & os.ST_NOSUID]
fautes += ['/dev/%s est de trop' % x for x in sorted(set(os.listdir('/dev')) - {'null', 'zero', 'random', 'urandom'})]
for x in ('/', '/usr', '/jeu', '/jeu/code', '/jeu/registre', '/jeu/rust'):
    if os.access(x, os.W_OK):
        fautes.append('%s peut s\'écrire' % x)
fautes += ['variable %s' % x for x in os.environ if x not in ('HOME', 'TMPDIR', 'PATH', 'LANG', 'LC_CTYPE', 'PYTHONDONTWRITEBYTECODE', 'COSMOS_RUST')]
fautes += ['%s ne peut pas s\'écrire' % x for x in ('/jeu/sortie', '/jeu/tmp', '/jeu/rust/tmp') if not os.access(x, os.W_OK)]
sys.exit('cage : ' + ' ; '.join(fautes) if fautes else 0)
SONDE
dans "$@" < /dev/null > /dev/null 2>&1

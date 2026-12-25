#!/bin/sh
# Ouvre le lanceur du cosmos, sous Linux et macOS : « sh cosmos.sh », à la racine du dépôt. Rien n'est installé, rien n'est téléchargé.
# un dossier relatif, « . » ou une entrée vide dans PATH : un « python3 » posé dans le dossier où l'on est serait lancé à la place du vrai
propre=; set -f; IFS=:
for d in $PATH; do case $d in /*) propre=$propre:$d ;; esac; done
unset IFS; set +f; PATH=${propre#:}; export PATH
ici=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd) || exit 1
trap '' HUP                                                    # fermer ce terminal ne tue pas le lanceur : l'agent resterait seul, sans personne pour l'arrêter
for p in python3 python3.14 python3.13 python3.12 python3.11 python3.10 python3.9 python; do
  c=$(command -v "$p") || continue
  case $c in /*) ;; *) continue ;; esac                        # un raccourci de ce nom : pas un programme
  # sur un Mac sans les outils d'Apple, ce python3-là n'est qu'un bouton qui propose de les installer
  [ "$c" = /usr/bin/python3 ] && [ "$(uname)" = Darwin ] && ! xcode-select -p >/dev/null 2>&1 && continue
  "$c" -E -s -c 'import sys; sys.exit(sys.version_info < (3, 9))' 2>/dev/null && exec "$c" -E -s -B "$ici/cosmos/lanceur/lanceur.py" "$@"
done
echo 'Il manque Python 3.9 ou plus récent : installe « python3 » avec les logiciels de ton système, ou prends-le sur python.org, puis recommence.' >&2
echo 'Python 3.9 or later is missing: install "python3" with the software of your system, or get it from python.org, then start again.' >&2
exit 1

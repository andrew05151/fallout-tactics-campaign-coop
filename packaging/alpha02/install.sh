#!/bin/sh
# Fallout Tactics Co-op installer for Linux: the choices of the Windows Setup, asked as text.  With arguments it runs the install action
# directly (install.sh --source DIR --target DIR [--solo DIR]).
set -eu
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
python3 -c 'import sys; sys.exit(sys.version_info < (3,10))' || { echo "Python 3.10 or newer is needed." >&2; exit 1; }
run() { python3 -B "$here/alpha02_install.py" "$@"; }
[ $# -eq 0 ] || { run install "$@"; exit; }
# A folder may be typed with a slash at the end; "<folder>/ Solo" would lie inside it.
ask() {
    printf '%s' "$1" >&2; IFS= read -r answer
    while :; do case $answer in ?*/) answer=${answer%/} ;; *) break ;; esac; done
    case $answer in '~/'*) answer=$HOME/${answer#'~/'} ;; esac      # the shell does not expand a typed "~"
    printf '%s' "$answer"
}

echo "Fallout Tactics: Co-op 1.4"
echo "  1) Install the co-op game"
echo "  2) Set up Solo Play (a second copy, about 1.7 GB)"
echo "  3) Bring saves from an earlier co-op folder"
echo "  4) Uninstall"
case $(ask 'Choose 1-4: ') in
1)
    source=$(ask 'Original GOG Fallout Tactics folder: ')
    target=$(ask 'New co-op game folder: ')
    solo=$(ask 'Also set up Solo Play in "'"$target"' Solo"? [y/N] ')
    old=$(ask 'Earlier co-op folder to bring saves from (empty for none): ')
    # everything the import needs is looked at before a file is written
    [ -z "$old" ] || run check-import --from "$old" --target "$target" || {
        echo "Nothing was installed.  Or leave the earlier folder empty, install, and bring the saves later (choice 3)." >&2; exit 1; }
    run install --source "$source" --target "$target"
    run verify --target "$target"
    case $solo in [Yy]*) run install --source "$source" --solo "$target Solo" --for "$target" ;; esac
    [ -z "$old" ] || run import-saves --from "$old" --target "$target" || {
        echo "Installed, but not all saves were brought over.  Keep the earlier folder." >&2; exit 3; }
    echo "Installed and verified." ;;
2)
    source=$(ask 'Original GOG Fallout Tactics folder: ')
    # saves are only brought into the Solo Play folder that was set up for the game, beside it
    game=$(ask 'Co-op 1.4 game folder it belongs to (empty for none): ')
    if [ -n "$game" ]; then run install --source "$source" --solo "$game Solo" --for "$game"
    else run install --source "$source" --solo "$(ask 'New Solo Play folder: ')"; fi ;;
3)
    old=$(ask 'Earlier co-op game folder: ')
    run import-saves --from "$old" --target "$(ask 'Co-op 1.4 game folder: ')" ;;
4)
    target=$(ask 'Game folder to remove: ')
    delete=$(ask 'Also delete saved games (cannot be undone)? [y/N] ')
    case $delete in [Yy]*) run uninstall --target "$target" --delete-saves ;; *) run uninstall --target "$target" ;; esac ;;
*) echo "Nothing was changed." ;;
esac

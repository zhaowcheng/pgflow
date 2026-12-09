#!/usr/bin/env bash
# Set the interpreter of all elf files in `BINDIR` to `INTERP`.

set -e

PROGNAME=$(basename "$0")
if [[ $# != 2 ]]; then
    echo "Usage: $PROGNAME BINDIR INTERP" >&2
    exit 1
fi

BINDIR=$1
INTERP=$2

. "$(dirname "${BASH_SOURCE[0]}")/common/elf.sh"

while IFS= read -r elf; do
    if [[ $(patchelf --print-interpreter "$elf") != $INTERP ]]; then
        echo "Set the interpreter of $elf to $INTERP"
        patchelf --set-interpreter "$INTERP" "$elf"
    fi
done < <(find_dynamic_elfs "$BINDIR" executable)

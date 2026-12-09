#!/bin/bash -e
# Check the deps of all elf files in `ELFDIR`.

PROGNAME=$(basename "$0")
if [[ $# -lt 1 ]]; then
    echo "Usage: $PROGNAME ELFDIR" >&2
    exit 1
fi

ELFDIR=$1

. "$(dirname "${BASH_SOURCE[0]}")/common/elf.sh"

while IFS= read -r elf; do
    echo "Checking $elf"
    ldd "$elf"
    if [[ $(ldd "$elf" 2>&1) == *"not found"* ]]; then
        echo "ERROR: Some dependencies for $elf cannot be found."
        exit 2
    fi
done < <(find_dynamic_elfs "$ELFDIR" 'executable|shared object')

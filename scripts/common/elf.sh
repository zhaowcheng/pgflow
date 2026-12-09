#!/usr/bin/env bash
# Find dynamically linked ELF files for the build node's architecture.

case "$(uname -m)" in
    x86_64)         ELF_ARCH="x86-64" ;;
    aarch64)        ELF_ARCH="aarch64" ;;
    loongarch64)    ELF_ARCH="LoongArch" ;;
    *)              echo "Unsupported architecture: $(uname -m)" >&2; return 1 ;;
esac

find_dynamic_elfs() {
    local elfdir=$1
    local elf_types=$2

    find "$elfdir" -type f -exec file {} + \
        | grep ELF | grep -E "$elf_types" | grep "$ELF_ARCH" \
        | grep dynamically | grep -E "SYSV|GNU/Linux" | cut -d: -f1
}

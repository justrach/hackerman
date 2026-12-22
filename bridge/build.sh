#!/bin/sh
# Builds fork-bridge. Fetches Fire, adds process support from fire-proc.patch, then compiles bridge.fire.
set -eu
cd "$(dirname "$0")"
pkg-config --exists z3 || { echo "needs Z3 and pkg-config: brew install pkg-config z3 (or set PKG_CONFIG_PATH to z3.pc's folder)" >&2; exit 1; }
base=48b8861f8678e4a83241073a393de05491983d67
if [ ! -d .firelang ]; then
    git clone -q https://github.com/justrach/firelang .firelang
    git -C .firelang checkout -q "$base"
    git -C .firelang apply "$PWD/fire-proc.patch"
fi
.firelang/firec build bridge.fire -o fork-bridge

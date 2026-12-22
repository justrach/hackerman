#!/bin/sh
# Gets nanoharness from just before the fix, with its history removed so an agent cannot find the answer there.
set -eu
cd "$(dirname "$0")/.."
base=e97359b5bcbf172b8f0666a01222a2a924689304
[ ! -d .repos/nanoharness ] || { echo ".repos/nanoharness is already there"; exit 0; }
mkdir -p .repos; tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
git -C "$tmp" init -q; git -C "$tmp" fetch -q --depth 1 https://github.com/justrach/nanoharness "$base"
git -C "$tmp" archive FETCH_HEAD -o "$tmp/src.tar"
r=.repos/nanoharness; mkdir $r; tar -xf "$tmp/src.tar" -C $r; git -C $r init -q -b main; git -C $r add -A
git -C $r -c user.name=interleave -c user.email=interleave@localhost commit -qm "nanoharness before the fix"
git -C $r bundle create -q ../nanoharness.bundle HEAD main

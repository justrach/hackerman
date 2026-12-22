#!/bin/sh
# fork.sh POINT NAME: start a machine that carries on from POINT. Prints its id.
set -eu
disk=$(vx point get "$1" --json | jq -er '.disks[] | select(.name == "boot") | .disk')
copy=$(vx disk copy "$disk" --name "$2-boot" --json | jq -er .id)
vx machine create "$copy" --point "$1" --name "$2" --wait --json | jq -er .id

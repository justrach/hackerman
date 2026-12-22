#!/bin/sh
# Starts the ticket shop in a machine with no network, lets two buyers see the last ticket, and captures that moment.
# Prints the point's id on its last line. Run from the repository root after `. server/connect.sh`.
set -eu
cd "$(dirname "$0")/.."
repo=.repos/shop
if [ ! -d $repo ]; then
    mkdir -p .repos; cp -R shop $repo; git -C $repo init -q -b main; git -C $repo add -A
    git -C $repo -c user.name=interleave -c user.email=interleave@localhost commit -qm "Ticket shop with a double-booking bug"
fi
disk=$(vx disk from-image docker.io/library/python:3.13 --name shop-boot --json | jq -er .id); vx disk wait "$disk" >&2
m=$(vx machine create "$disk" --name shop-source --cpus 2 --memory 1G --json -- \
    sh -c 'while [ ! -f /srv/shop/app.py ]; do sleep 0.2; done; cd /srv/shop && exec python3 app.py' | jq -er .id)
vx machine wait "$m" running >&2
git -C $repo bundle create -q ../shop.bundle HEAD main
vx machine exec --no-terminal --input "$m" -- sh -ec 'cat > /tmp/shop.bundle; git clone -q -b main /tmp/shop.bundle /srv/shop; git -C /srv/shop remote remove origin' < .repos/shop.bundle
vx machine exec --no-terminal "$m" -- sh -ec '
    n=0; until curl -sf localhost:8080/state >/dev/null; do n=$((n + 1)); [ $n -lt 50 ]; sleep 0.2; done
    curl -s "localhost:8080/look?buyer=A"; curl -s "localhost:8080/look?buyer=B"; curl -s localhost:8080/state' >&2
point=$(vx machine capture "$m" --name both-saw-last-ticket --json | jq -er .id); vx point wait "$point" >&2
echo "$point"

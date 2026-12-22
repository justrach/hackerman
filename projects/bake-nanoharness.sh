#!/bin/sh
# Builds the nanoharness machine: code, Rust, dependencies and a warm test build. Takes its network away, then captures it.
# Prints the point's id on its last line. Run from the repository root after `. server/connect.sh`.
set -eu
cd "$(dirname "$0")/.."
projects/fetch-nanoharness.sh >&2
disk=$(vx disk from-image docker.io/library/rust:1.97.1 --name rust-boot --json | jq -er .id); vx disk wait "$disk" >&2
vx disk grow "$disk" 20G >&2
net=$(vx network create --name bake --json | jq -er .id)
m=$(vx machine create "$disk" --name nano-source --cpus 4 --memory 6G --net "eth0=$net" --json -- sleep infinity | jq -er .id)
vx machine wait "$m" running >&2
guest() { vx machine exec --no-terminal --timeout 900s "$m" -- bash -euo pipefail -c "cd /srv/repo; $1" >&2; }
vx machine exec --no-terminal --input "$m" -- bash -euo pipefail -c 'cat > /tmp/repo.bundle; git clone -q -b main /tmp/repo.bundle /srv/repo; git -C /srv/repo remote remove origin' < .repos/nanoharness.bundle
T='cargo test --locked -p harness-rpc --lib 2>&1'
guest 'rustup component add rustfmt clippy >/dev/null 2>&1; SECONDS=0; cargo fetch --locked 2>&1 | tail -2; echo fetch_secs=$SECONDS'
guest "printf '[net]\noffline = true\n' > \$CARGO_HOME/config.toml; SECONDS=0; $T | tail -4; echo cold_secs=\$SECONDS"
vx machine unplug "$m" eth0 >&2
guest 'if curl -sS -m 5 https://index.crates.io/config.json >/dev/null 2>&1; then echo STILL ONLINE; exit 1; fi; echo offline'
point=$(vx machine capture "$m" --name nano-before-fix --json | jq -er .id); vx point wait "$point" >&2
echo "$point"

#!/bin/sh
# Runs a private nanoharness engine (own data, own port) whose graff is the fork bridge. Keep it running.
set -eu
cd "$(dirname "$0")/.."; . server/connect.sh; H=$PWD; mkdir -p .nano/data; cd .nano
export HARNESS_DATA_DIR=$H/.nano/data HARNESS_IPC_PORT=$ENGINE_PORT HARNESS_OFFLINE=1 DO_NOT_TRACK=1 HARNESS_AUTO_UPDATE=0 HARNESS_NO_LOGIN_SHELL=1 HARNESS_WORKTREES_DIR=$H/.nano/worktrees
export GRAFF_EXECUTABLE=$H/bridge/fork-bridge FORK_BRIDGE_MACHINES=$H/.nano/machines FORK_BRIDGE_REQUIRE=1 FORK_BRIDGE_VX=$H/rl/vx-record
exec "$CODEGRAFF/harness-engine" headless

# Source this from the repository root: `. server/connect.sh`. Opens the tunnel if needed and points vx at the server.
[ -f config ] || { echo "copy config.example to config first" >&2; return 1 2>/dev/null || exit 1; }
set -a; . ./config; set +a
nc -z 127.0.0.1 7400 2>/dev/null || ssh -o ServerAliveInterval=15 -o ExitOnForwardFailure=yes -fN -L "127.0.0.1:7400:$SERVER:7400" "root@$SERVER"
export VIRTAX_API=127.0.0.1 VIRTAX_API_KEY="$(cat "$API_KEY_FILE")" PATH="$HOME/.local/bin:$PATH"

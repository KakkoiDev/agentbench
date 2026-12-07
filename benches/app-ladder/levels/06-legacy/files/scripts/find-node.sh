# Sourced by start.sh and test.sh: sets NODE to a Node.js binary (>= 20).
# `node` on PATH wins; otherwise the usual install places are tried.
NODE="$(command -v node 2>/dev/null)"
if [ -z "$NODE" ]; then
  for candidate in /opt/homebrew/bin/node /usr/local/bin/node "/etc/profiles/per-user/$USER/bin/node" \
                   "$HOME/.nix-profile/bin/node" /run/current-system/sw/bin/node /usr/bin/node /etc/profiles/per-user/*/bin/node; do
    if [ -x "$candidate" ]; then NODE="$candidate"; break; fi
  done
fi
if [ -z "$NODE" ]; then
  echo "Node.js not found: put node on PATH" >&2
  exit 1
fi

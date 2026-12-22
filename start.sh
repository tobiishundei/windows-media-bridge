#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
set -euo pipefail
root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
if [[ "${EUID}" -eq 0 ]]; then
    echo "Run as your normal WSL user, not root." >&2
    exit 1
fi
exec /usr/bin/python3 "$root/bridge.py" "$@"

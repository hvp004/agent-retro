#!/usr/bin/env bash
# Copies the demo session logs into the eval's workspace, where the case prompt points --root.
set -euo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cp -R "$here/../fixtures/logs" ./logs

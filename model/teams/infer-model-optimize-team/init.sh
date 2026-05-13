#!/bin/bash
# Compatibility wrapper. The active model infer plugin lives under plugins-official/model-infer-optimize.
set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PLUGIN_DIR="$(cd "$SCRIPT_DIR/../../../plugins-official/model-infer-optimize" && pwd)"

echo "model/teams/infer-model-optimize-team has moved to plugins-official/model-infer-optimize."
echo "Forwarding to: $PLUGIN_DIR/init.sh"
echo ""

exec "$PLUGIN_DIR/init.sh" "$@"

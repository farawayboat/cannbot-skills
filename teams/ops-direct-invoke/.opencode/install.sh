#!/usr/bin/env bash
# ----------------------------------------------------------------------------------------------------------
# Copyright (c) 2026 Huawei Technologies Co., Ltd.
# This program is free software, you can redistribute it and/or modify it under the terms and conditions of
# CANN Open Software License Agreement Version 2.0 (the "License").
# Please refer to the License for details. You may not use this file except in compliance with the License.
# THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
# INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
# See LICENSE in the root of the software repository for the full text of the License.
# ----------------------------------------------------------------------------------------------------------
#
# One-line installer for CANNBot (ops-direct-invoke) OpenCode integration.
#
# Usage:
#   bash install.sh                          # Install from local clone
#   bash <(curl -s <raw-url>/install.sh)     # Install from remote
#
# What it does:
#   1. Clone (or update) the cann/skills repo
#   2. Symlink plugin JS   → ~/.config/opencode/plugins/cann-skills.js
#   3. Symlink skills dir  → ~/.config/opencode/skills/cann
#   4. Symlink agent files → ~/.config/opencode/agents/ascendc-kernel-*.md
#
set -euo pipefail

REPO_URL="https://gitcode.com/yanhf/cann_skills.git"
CLONE_DIR="$HOME/.config/opencode/cann-skills"
TEAM="teams/ops-direct-invoke"

GREEN='\033[0;32m'
CYAN='\033[0;36m'
NC='\033[0m'

info() { echo -e "${CYAN}→${NC} $*"; }
ok()   { echo -e "${GREEN}✓${NC} $*"; }

echo ""
echo "CANNBot (ops-direct-invoke) — OpenCode Installer"
echo ""

# Step 1: Clone or update
info "Setting up repository..."
if [ -d "$CLONE_DIR/.git" ]; then
  cd "$CLONE_DIR" && git pull --quiet 2>/dev/null || true
  ok "Repository updated: $CLONE_DIR"
else
  git clone --quiet -b dev "$REPO_URL" "$CLONE_DIR"
  ok "Repository cloned: $CLONE_DIR"
fi

TEAM_DIR="$CLONE_DIR/$TEAM"
if [ ! -d "$TEAM_DIR" ]; then
  echo "Error: Team directory not found: $TEAM_DIR" >&2
  exit 1
fi

# Step 2: Symlink plugin
info "Registering plugin..."
mkdir -p "$HOME/.config/opencode/plugins"
ln -sf "$TEAM_DIR/.opencode/plugins/cann-skills.js" "$HOME/.config/opencode/plugins/cann-skills.js"
ok "Plugin: cann-skills.js"

# Step 3: Symlink skills
info "Linking skills..."
mkdir -p "$HOME/.config/opencode/skills"
rm -rf "$HOME/.config/opencode/skills/cann"
ln -sfn "$TEAM_DIR/skills" "$HOME/.config/opencode/skills/cann"
skill_count=$(ls -d "$TEAM_DIR/skills"/*/ 2>/dev/null | wc -l)
ok "Skills: $skill_count linked"

# Step 4: Symlink agents
info "Linking agents..."
mkdir -p "$HOME/.config/opencode/agents"
agent_count=0
for f in "$TEAM_DIR/.opencode/agents"/*.md; do
  [ -f "$f" ] || continue
  ln -sf "$f" "$HOME/.config/opencode/agents/$(basename "$f")"
  agent_count=$((agent_count + 1))
done
ok "Agents: $agent_count linked"

# Summary
echo ""
echo -e "${GREEN}✓ CANNBot installed for OpenCode!${NC}"
echo ""
echo "  Restart OpenCode to activate, then try:"
echo "  帮我开发一个 abs 算子，支持 float16 数据类型"
echo ""
echo "  To update:  cd $CLONE_DIR && git pull"
echo "  To remove:  rm ~/.config/opencode/plugins/cann-skills.js"
echo "              rm ~/.config/opencode/skills/cann"
echo "              rm ~/.config/opencode/agents/ascendc-kernel-*.md"
echo ""

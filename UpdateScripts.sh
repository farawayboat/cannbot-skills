# 安装到 OpenCode
mkdir -p ~/.config/opencode/skills
mkdir -p ~/.config/opencode/agents
rm -rf ~/.config/opencode/skills/*
rm -rf ~/.config/opencode/agents/*
cp -r ./ops/skills/ ~/.config/opencode/skills/
cp -r ./ops/agents/ ~/.config/opencode/agents/
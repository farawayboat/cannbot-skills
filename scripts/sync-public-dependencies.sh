#!/bin/bash
set -e

# ===== 配置 =====
PUBLIC_REPO_URL="${PUBLIC_REPO_URL:-https://gitcode.com/cann/skills.git}"
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PUBLIC_REPO_CACHE="${PUBLIC_REPO_CACHE:-${SCRIPT_DIR}/.public-repo-cache}"
PUBLIC_REPO="${PUBLIC_REPO:-$PUBLIC_REPO_CACHE}"
PRIVATE_REPO="${PRIVATE_REPO:-.}"

# ===== 颜色输出 =====
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# ===== 全局变量 =====
MODE="sync"  # sync | clean | all
TARGET_TEAM=""
DRY_RUN=false

# ===== Team → Agents 映射表 =====
declare -A team_agents
team_agents=(
    ["ascendc-review-team"]="ascendc-ops-reviewer"
    ["ops-registry-invoke"]="ascendc-ops-architect ascendc-ops-developer ascendc-ops-reviewer ascendc-ops-tester"
)

# ===== 函数定义 =====

# 显示帮助信息
show_help() {
    cat << EOF
仓库管理简化脚本 - 自动清理重复内容、补全 agents 声明并同步依赖

用法:
  $0 [选项] [模式]

模式:
  --clean        清理模式：删除私仓中与开源仓重复的内容
  --sync         同步模式：自动补全 agents 声明 + 同步 Team 依赖的开源内容（默认）
  --all          完整模式：先清理重复，再补全 agents 声明，最后同步依赖

选项:
  --team <name>  只处理指定 team
  --dry-run      预览模式，不实际修改文件
  --help         显示帮助信息

环境变量:
  PUBLIC_REPO_URL  开源仓 Git 地址（默认: https://gitcode.com/cann/skills.git）
  PUBLIC_REPO_CACHE 本地缓存路径（默认: 脚本目录/.public-repo-cache）
  PUBLIC_REPO      覆盖开源仓本地路径（默认: 使用缓存路径）
  PRIVATE_REPO     私仓路径（默认: .）

示例:
  # 清理重复内容
  $0 --clean

  # 同步依赖（自动补全 agents 声明）
  $0 --sync
  $0  # 默认就是 --sync

  # 完整流程：清理 + 补全 agents + 同步
  $0 --all

  # 预览模式（不实际修改文件）
  $0 --dry-run

  # 指定开源仓 Git 地址
  PUBLIC_REPO_URL=https://your-git/repo.git $0 --all

  # 使用本地路径（跳过 Git 拉取）
  PUBLIC_REPO=/path/to/local/repo $0 --all
EOF
}

# 解析命令行参数
parse_args() {
    while [[ $# -gt 0 ]]; do
        case $1 in
            --clean)
                MODE="clean"
                shift
                ;;
            --sync)
                MODE="sync"
                shift
                ;;
            --all)
                MODE="all"
                shift
                ;;
            --team)
                TARGET_TEAM="$2"
                shift 2
                ;;
            --dry-run)
                DRY_RUN=true
                shift
                ;;
            --help|-h)
                show_help
                exit 0
                ;;
            *)
                echo -e "${RED}错误: 未知参数 $1${NC}"
                show_help
                exit 1
                ;;
        esac
    done
}

# 0. 拉取/更新开源仓
ensure_public_repo() {
    # 如果用户手动指定了 PUBLIC_REPO 路径（且不是默认缓存路径），则直接使用，不拉取
    if [ -n "${PUBLIC_REPO+x}" ] && [ "$PUBLIC_REPO" != "$PUBLIC_REPO_CACHE" ]; then
        if [ ! -d "$PUBLIC_REPO" ]; then
            echo -e "${RED}错误: 手动指定的开源仓路径不存在: $PUBLIC_REPO${NC}"
            exit 1
        fi
        return 0
    fi

    echo -e "${BLUE}=========================================${NC}"
    echo -e "${BLUE}检查/拉取开源仓...${NC}"
    echo -e "${BLUE}仓库地址: $PUBLIC_REPO_URL${NC}"
    echo -e "${BLUE}缓存路径: $PUBLIC_REPO_CACHE${NC}"
    echo -e "${BLUE}=========================================${NC}"

    if [ -d "$PUBLIC_REPO_CACHE/.git" ]; then
        # 已有缓存，执行 git pull
        echo -e "${BLUE}发现本地缓存，正在拉取最新代码...${NC}"
        cd "$PUBLIC_REPO_CACHE"
        if git pull --rebase --quiet 2>/dev/null; then
            echo -e "${GREEN}✅ 开源仓缓存已更新${NC}"
        else
            echo -e "${YELLOW}⚠️  git pull 失败，继续使用本地缓存${NC}"
        fi
        cd - > /dev/null
    else
        # 首次克隆
        echo -e "${BLUE}首次使用，正在克隆开源仓...${NC}"
        # 删除可能存在的旧缓存目录
        rm -rf "$PUBLIC_REPO_CACHE"
        if git clone --quiet "$PUBLIC_REPO_URL" "$PUBLIC_REPO_CACHE" 2>/dev/null; then
            echo -e "${GREEN}✅ 开源仓克隆完成${NC}"
        else
            echo -e "${RED}错误: 克隆开源仓失败: $PUBLIC_REPO_URL${NC}"
            exit 1
        fi
    fi

    # 确保 PUBLIC_REPO 指向缓存路径
    PUBLIC_REPO="$PUBLIC_REPO_CACHE"
}

# 日志记录
log() {
    local status="$1"
    local message="$2"
    local timestamp=$(date "+%Y-%m-%d %H:%M:%S")
    
    echo -e "${BLUE}[$timestamp]${NC} [$status] $message"
}

# 白名单保护检查：白名单文件不存在时保护全部，否则只保护白名单中列出的项
is_protected() {
    local dep_name="$1"
    local dep_type="$2"
    local whitelist="${PRIVATE_PROTECT_LIST:-$SCRIPT_DIR/private-protect.list}"
    
    if [ ! -f "$whitelist" ]; then
        return 0
    fi
    
    grep -qE "^\s*${dep_type}\s*:\s*${dep_name}\s*$" "$whitelist" && return 0
    grep -qE "^\s*${dep_name}\s*$" "$whitelist" && return 0
    
    return 1
}

# 检查 agents 是否存在（私仓或开源仓）
check_agents_exist() {
    local agents=("$@")
    local all_exist=true

    for agent in "${agents[@]}"; do
        if [ ! -d "agents/$agent" ] && [ ! -d "$PUBLIC_REPO/agents/$agent" ]; then
            echo -e "    ${RED}❌ $agent 不存在于私仓或开源仓${NC}"
            all_exist=false
        fi
    done

    if [ "$all_exist" = true ]; then
        echo -e "    ${GREEN}✅ 所有 agents 都存在${NC}"
    fi
}

# 向 Team AGENTS.md 插入 agents 依赖段
add_agents_to_team() {
    local team_dir="$1"
    shift
    local agents=("$@")
    local agents_file="$team_dir/AGENTS.md"

    if [ ! -f "$agents_file" ]; then
        echo -e "    ${RED}❌ AGENTS.md 不存在${NC}"
        return 1
    fi

    if grep -q "^agents:" "$agents_file"; then
        echo -e "    ${YELLOW}⚠️  已存在 agents 依赖，跳过${NC}"
        return 0
    fi

    if [ "$DRY_RUN" = true ]; then
        echo -e "    ${YELLOW}[dry-run] 将添加 agents: ${agents[*]}${NC}"
        return 0
    fi

    cp "$agents_file" "$agents_file.bak"

    local temp_file=$(mktemp)
    local in_skills=false
    local agents_inserted=false

    while IFS= read -r line; do
        if echo "$line" | grep -qE '^skills:'; then
            in_skills=true
            echo "$line" >> "$temp_file"
            continue
        fi

        if [ "$in_skills" = true ] && [ "$agents_inserted" = false ]; then
            if echo "$line" | grep -qE '^  - '; then
                echo "$line" >> "$temp_file"
                continue
            else
                echo "agents:" >> "$temp_file"
                for agent in "${agents[@]}"; do
                    echo "  - $agent" >> "$temp_file"
                done
                echo "" >> "$temp_file"
                agents_inserted=true
                in_skills=false
                echo "$line" >> "$temp_file"
                continue
            fi
        fi

        echo "$line" >> "$temp_file"
    done < "$agents_file"

    if [ "$agents_inserted" = false ]; then
        echo "agents:" >> "$temp_file"
        for agent in "${agents[@]}"; do
            echo "  - $agent" >> "$temp_file"
        done
        echo "" >> "$temp_file"
    fi

    mv "$temp_file" "$agents_file"
    rm -f "$agents_file.bak"

    echo -e "    ${GREEN}✅ 已添加 agents 依赖${NC}"
}

# 遍历所有 Teams，自动补全缺失的 agents 声明
add_agents_dependencies() {
    echo -e "${BLUE}=========================================${NC}"
    echo -e "${BLUE}自动补全 Teams agents 依赖${NC}"
    echo -e "${BLUE}=========================================${NC}"

    local changed_count=0

    for team_dir in teams/*/; do
        [ ! -d "$team_dir" ] && continue
        local team_name=$(basename "$team_dir")

        if [ -n "$TARGET_TEAM" ] && [ "$team_name" != "$TARGET_TEAM" ]; then
            continue
        fi

        echo -e "${BLUE}📂 Team: $team_name${NC}"

        local agents_str="${team_agents[$team_name]}"
        if [ -z "$agents_str" ]; then
            echo -e "  ${YELLOW}⚠️  未定义 agents 映射，跳过${NC}"
            echo ""
            continue
        fi

        IFS=' ' read -r -a agents <<< "$agents_str"

        echo -e "  ${BLUE}映射的 agents:${NC}"
        for agent in "${agents[@]}"; do
            echo -e "    - $agent"
        done

        if grep -q "^agents:" "$team_dir/AGENTS.md" 2>/dev/null; then
            echo -e "  ${GREEN}✓  AGENTS.md 已包含 agents 声明，跳过${NC}"
        else
            check_agents_exist "${agents[@]}"
            add_agents_to_team "$team_dir" "${agents[@]}"
            changed_count=$((changed_count + 1))
        fi

        echo ""
    done

    if [ "$changed_count" -gt 0 ]; then
        echo -e "${GREEN}✅ 已补全 $changed_count 个 Team 的 agents 依赖${NC}"
    else
        echo -e "${GREEN}✓  所有 Teams 的 agents 依赖已就绪${NC}"
    fi
    echo ""
}

# 1. 扫描重复内容
scan_duplicates() {
    local duplicate_skills=""
    local duplicate_agents=""
    local duplicate_teams=""
    
    # 扫描 skills
    if [ -d "skills" ] && [ -d "$PUBLIC_REPO/skills" ]; then
        local private_skills=$(ls -1 skills/ 2>/dev/null | sort || true)
        local public_skills=$(ls -1 "$PUBLIC_REPO/skills/" 2>/dev/null | sort || true)
        duplicate_skills=$(comm -12 <(echo "$private_skills") <(echo "$public_skills") | grep -v '^$' || true)
    fi
    
    # 扫描 agents
    if [ -d "agents" ] && [ -d "$PUBLIC_REPO/agents" ]; then
        local private_agents=$(ls -1 agents/ 2>/dev/null | sort || true)
        local public_agents=$(ls -1 "$PUBLIC_REPO/agents/" 2>/dev/null | sort || true)
        duplicate_agents=$(comm -12 <(echo "$private_agents") <(echo "$public_agents") | grep -v '^$' || true)
    fi
    
    # 扫描 teams
    if [ -d "teams" ] && [ -d "$PUBLIC_REPO/teams" ]; then
        local private_teams=$(ls -1 teams/ 2>/dev/null | sort || true)
        local public_teams=$(ls -1 "$PUBLIC_REPO/teams/" 2>/dev/null | sort || true)
        duplicate_teams=$(comm -12 <(echo "$private_teams") <(echo "$public_teams") | grep -v '^$' || true)
    fi
    
    # 返回结果（使用特殊分隔符，每个类型占一行）
    echo "===DUPLICATE_SKILLS_START==="
    echo "$duplicate_skills"
    echo "===DUPLICATE_SKILLS_END==="
    echo "===DUPLICATE_AGENTS_START==="
    echo "$duplicate_agents"
    echo "===DUPLICATE_AGENTS_END==="
    echo "===DUPLICATE_TEAMS_START==="
    echo "$duplicate_teams"
    echo "===DUPLICATE_TEAMS_END==="
}

# 2. 删除重复内容
clean_duplicates() {
    echo -e "${BLUE}=========================================${NC}"
    echo -e "${BLUE}清理模式 - 删除重复内容${NC}"
    echo -e "${BLUE}=========================================${NC}"
    
    # 检查开源仓路径
    if [ ! -d "$PUBLIC_REPO" ]; then
        echo -e "${RED}错误: 开源仓路径不存在: $PUBLIC_REPO${NC}"
        exit 1
    fi
    
    # 扫描重复内容
    local duplicates=$(scan_duplicates)
    
    # 解析 skills（新格式）
    local duplicate_skills=$(echo "$duplicates" | sed -n '/===DUPLICATE_SKILLS_START===/,/===DUPLICATE_SKILLS_END===/p' | grep -v '^===' | grep -v '^$' || true)
    
    # 解析 agents
    local duplicate_agents=$(echo "$duplicates" | sed -n '/===DUPLICATE_AGENTS_START===/,/===DUPLICATE_AGENTS_END===/p' | grep -v '^===' | grep -v '^$' || true)
    
    # 解析 teams
    local duplicate_teams=$(echo "$duplicates" | sed -n '/===DUPLICATE_TEAMS_START===/,/===DUPLICATE_TEAMS_END===/p' | grep -v '^===' | grep -v '^$' || true)
    
    # 统计数量
    local skill_count=$(echo "$duplicate_skills" | grep -v '^$' | wc -l)
    local agent_count=$(echo "$duplicate_agents" | grep -v '^$' | wc -l)
    local team_count=$(echo "$duplicate_teams" | grep -v '^$' | wc -l)
    local total_count=$((skill_count + agent_count + team_count))
    
    if [ $total_count -eq 0 ]; then
        echo -e "${GREEN}✓ 未发现重复内容${NC}"
        return 0
    fi
    
    # 显示重复内容
    echo -e "${YELLOW}=== 发现重复内容 ===${NC}"
    echo ""
    
    if [ $skill_count -gt 0 ]; then
        echo -e "${YELLOW}Skills ($skill_count 个):${NC}"
        echo "$duplicate_skills" | while read skill; do
            [ -n "$skill" ] && echo "  - $skill"
        done
        echo ""
    fi
    
    if [ $agent_count -gt 0 ]; then
        echo -e "${YELLOW}Agents ($agent_count 个):${NC}"
        echo "$duplicate_agents" | while read agent; do
            [ -n "$agent" ] && echo "  - $agent"
        done
        echo ""
    fi
    
    if [ $team_count -gt 0 ]; then
        echo -e "${YELLOW}Teams ($team_count 个):${NC}"
        echo "$duplicate_teams" | while read team; do
            [ -n "$team" ] && echo "  - $team"
        done
        echo ""
    fi
    
    echo -e "${YELLOW}总计: $total_count 个重复项${NC}"
    echo ""
    
    # 删除重复内容（白名单保护项跳过）
    echo -e "${BLUE}开始处理...${NC}"
    local deleted_count=0
    local protected_count=0
    
    for skill in $duplicate_skills; do
        [ -z "$skill" ] && continue
        if [ -d "skills/$skill" ]; then
            if is_protected "$skill" "skill"; then
                log "PROTECTED" "skill/$skill (白名单保护)"
                echo -e "  ${GREEN}🔒 保留 skill/$skill (白名单保护)${NC}"
                protected_count=$((protected_count + 1)) || true
            else
                rm -rf "skills/$skill"
                log "DELETED" "skill/$skill"
                echo -e "  ${GREEN}✅ 已删除 skill/$skill${NC}"
                deleted_count=$((deleted_count + 1)) || true
            fi
        fi
    done
    
    for agent in $duplicate_agents; do
        [ -z "$agent" ] && continue
        if [ -d "agents/$agent" ]; then
            if is_protected "$agent" "agent"; then
                log "PROTECTED" "agent/$agent (白名单保护)"
                echo -e "  ${GREEN}🔒 保留 agent/$agent (白名单保护)${NC}"
                protected_count=$((protected_count + 1)) || true
            else
                rm -rf "agents/$agent"
                log "DELETED" "agent/$agent"
                echo -e "  ${GREEN}✅ 已删除 agent/$agent${NC}"
                deleted_count=$((deleted_count + 1)) || true
            fi
        fi
    done
    
    for team in $duplicate_teams; do
        [ -z "$team" ] && continue
        if [ -d "teams/$team" ]; then
            if is_protected "$team" "team"; then
                log "PROTECTED" "team/$team (白名单保护)"
                echo -e "  ${GREEN}🔒 保留 team/$team (白名单保护)${NC}"
                protected_count=$((protected_count + 1)) || true
            else
                rm -rf "teams/$team"
                log "DELETED" "team/$team"
                echo -e "  ${GREEN}✅ 已删除 team/$team${NC}"
                deleted_count=$((deleted_count + 1)) || true
            fi
        fi
    done
    
    echo ""
    echo -e "${GREEN}=========================================${NC}"
    echo -e "${GREEN}清理完成！已删除 $deleted_count 个，保护 $protected_count 个${NC}"
    echo -e "${GREEN}=========================================${NC}"
}

# 3. 解析 Team AGENTS.md 提取依赖
parse_all_dependencies() {
    local team_dir="$1"
    local agents_file="$team_dir/AGENTS.md"
    
    if [ ! -f "$agents_file" ]; then
        echo '{"skills":[],"agents":[],"teams":[]}'
        return
    fi
    
    # 提取 skills、agents、teams
    local skills=$(awk '/^skills:/ {flag=1; next} /^[^ ]/ {flag=0} flag && /^  - / {print $2}' "$agents_file" | jq -R -s -c 'split("\n") | map(select(length > 0))' 2>/dev/null || echo '[]')
    local agents=$(awk '/^agents:/ {flag=1; next} /^[^ ]/ {flag=0} flag && /^  - / {print $2}' "$agents_file" | jq -R -s -c 'split("\n") | map(select(length > 0))' 2>/dev/null || echo '[]')
    local teams=$(awk '/^teams:/ {flag=1; next} /^[^ ]/ {flag=0} flag && /^  - / {print $2}' "$agents_file" | jq -R -s -c 'split("\n") | map(select(length > 0))' 2>/dev/null || echo '[]')
    
    echo "{\"skills\":$skills,\"agents\":$agents,\"teams\":$teams}"
}

# 4. 检查依赖是否已存在私仓
check_exists() {
    local dep_name="$1"
    local dep_type="$2"
    local target_path="$PRIVATE_REPO/${dep_type}s/$dep_name"
    
    [ -d "$target_path" ]
}

# 5. 检测开源仓更新（通过文件内容 hash）
check_public_update() {
    local dep_name="$1"
    local dep_type="$2"
    local public_path="$PUBLIC_REPO/${dep_type}s/$dep_name"
    local private_path="$PRIVATE_REPO/${dep_type}s/$dep_name"
    
    if [ ! -d "$public_path" ]; then
        echo "NOT_IN_PUBLIC"
        return
    fi
    
    if [ ! -d "$private_path" ]; then
        echo "NOT_IN_PRIVATE"
        return
    fi
    
    # 计算文件内容 hash（排除 .git 目录）
    local public_hash=$(find "$public_path" -type f -not -path "*/.git/*" 2>/dev/null | sort | xargs sha256sum 2>/dev/null | sha256sum | awk '{print $1}')
    local private_hash=$(find "$private_path" -type f -not -path "*/.git/*" 2>/dev/null | sort | xargs sha256sum 2>/dev/null | sha256sum | awk '{print $1}')
    
    if [ "$public_hash" != "$private_hash" ]; then
        echo "UPDATED"
    else
        echo "NO_CHANGE"
    fi
}

# 6. 解析 agent 依赖的 skills
parse_agent_skills() {
    local agent_name="$1"
    local agent_file=""
    
    # 优先从私仓读取（支持私仓特有的 agent）
    if [ -f "agents/$agent_name/AGENT.md" ]; then
        agent_file="agents/$agent_name/AGENT.md"
    elif [ -f "agents/$agent_name/$agent_name.md" ]; then
        agent_file="agents/$agent_name/$agent_name.md"
    elif [ -f "$PUBLIC_REPO/agents/$agent_name/AGENT.md" ]; then
        agent_file="$PUBLIC_REPO/agents/$agent_name/AGENT.md"
    elif [ -f "$PUBLIC_REPO/agents/$agent_name/$agent_name.md" ]; then
        agent_file="$PUBLIC_REPO/agents/$agent_name/$agent_name.md"
    else
        echo ""
        return
    fi
    
    # 提取 skills 列表
    local skills=$(awk '/^skills:/ {flag=1; next} /^[^ ]/ {flag=0} flag && /^  - / {print $2}' "$agent_file" | grep -v '^$' || true)
    echo "$skills"
}

# 7. 同步 agent 依赖的 skills
sync_agent_skills() {
    local agent_name="$1"
    local agent_skills=$(parse_agent_skills "$agent_name")
    
    if [ -z "$agent_skills" ]; then
        return
    fi
    
    for skill in $agent_skills; do
        [ -z "$skill" ] && continue
        
        # 检查 skill 是否已存在
        if [ -d "skills/$skill" ]; then
            local update_status=$(check_public_update "$skill" "skill")
            if [ "$update_status" == "UPDATED" ]; then
                if is_protected "$skill" "skill"; then
                    echo -e "    ${GREEN}🔒  skill/$skill (agent依赖) 白名单保护，跳过同步${NC}"
                else
                    echo -e "    ${YELLOW}⚠️  skill/$skill (agent依赖) 已存在，开源仓有更新 → 自动覆盖${NC}"
                    sync_dependency "$skill" "skill"
                    echo -e "    ${GREEN}✅ skill/$skill (agent依赖) 已更新${NC}"
                fi
            else
                echo -e "    ${GREEN}✓  skill/$skill (agent依赖) 已存在，无更新${NC}"
            fi
        else
            if [ -d "$PUBLIC_REPO/skills/$skill" ]; then
                sync_dependency "$skill" "skill"
                echo -e "    ${GREEN}✅ skill/$skill (agent依赖) 已同步${NC}"
            else
                echo -e "    ${BLUE}ℹ️  skill/$skill (agent依赖) 开源仓不存在，跳过${NC}"
            fi
        fi
    done
}

# 8. 同步依赖（白名单保护项跳过）
sync_dependency() {
    local dep_name="$1"
    local dep_type="$2"
    local src_path="$PUBLIC_REPO/${dep_type}s/$dep_name"
    local dst_path="$PRIVATE_REPO/${dep_type}s/$dep_name"
    
    # 删除旧版本（如果存在）
    if [ -d "$dst_path" ]; then
        rm -rf "$dst_path"
    fi
    
    # 创建目标目录父级
    mkdir -p "$(dirname "$dst_path")"
    
    # 复制整个目录
    cp -r "$src_path" "$dst_path"
    
    # 如果是 agent，同步其依赖的 skills
    if [ "$dep_type" = "agent" ]; then
        sync_agent_skills "$dep_name"
    fi
    
    # 记录日志
    log "SYNCED" "$dep_type/$dep_name: $src_path → $dst_path"
}

# 7. 处理单个依赖类型
process_dependencies() {
    local deps="$1"
    local dep_type="$2"
    local team_name="$3"
    
    local deps_list=$(echo "$deps" | jq -r ".${dep_type}s[]" 2>/dev/null)
    
    if [ -z "$deps_list" ]; then
        echo -e "  ${BLUE}无${dep_type}依赖${NC}"
        return
    fi
    
    for dep_name in $deps_list; do
        [ -z "$dep_name" ] && continue
        
        if check_exists "$dep_name" "$dep_type"; then
            local update_status=$(check_public_update "$dep_name" "$dep_type")
            
            if [ "$update_status" == "UPDATED" ]; then
                if is_protected "$dep_name" "$dep_type"; then
                    echo -e "  ${GREEN}🔒  $dep_type/$dep_name 白名单保护，跳过同步${NC}"
                else
                    echo -e "  ${YELLOW}⚠️  $dep_type/$dep_name 已存在，开源仓有更新 → 自动覆盖${NC}"
                    sync_dependency "$dep_name" "$dep_type"
                    echo -e "  ${GREEN}✅ $dep_type/$dep_name 已更新${NC}"
                fi
            elif [ "$update_status" == "NO_CHANGE" ]; then
                echo -e "  ${GREEN}✓  $dep_type/$dep_name 已存在，无更新${NC}"
            else
                # 开源仓不存在，但私仓存在 - 这是私仓特有的内容
                echo -e "  ${BLUE}ℹ️  $dep_type/$dep_name 私仓特有，跳过同步${NC}"
                # 即使是私仓特有的 agent，也需要同步其依赖的 skills
                if [ "$dep_type" = "agent" ]; then
                    sync_agent_skills "$dep_name"
                fi
            fi
        else
            if [ -d "$PUBLIC_REPO/${dep_type}s/$dep_name" ]; then
                sync_dependency "$dep_name" "$dep_type"
                echo -e "  ${GREEN}✅ $dep_type/$dep_name 已同步${NC}"
            else
                # 开源仓不存在 - 检查是否是私仓特有的 agent
                if [ "$dep_type" = "agent" ] && [ -d "agents/$dep_name" ]; then
                    echo -e "  ${BLUE}ℹ️  $dep_type/$dep_name 开源仓不存在（私仓特有），跳过 agent 同步${NC}"
                    # 私仓特有的 agent，也需要同步其依赖的 skills
                    sync_agent_skills "$dep_name"
                else
                    echo -e "  ${BLUE}ℹ️  $dep_type/$dep_name 开源仓不存在，跳过${NC}"
                fi
            fi
        fi
    done
}

# 8. 同步依赖
sync_dependencies() {
    echo -e "${BLUE}=========================================${NC}"
    echo -e "${BLUE}同步模式 - 补全 Teams agents 依赖 + 同步 Team 依赖${NC}"
    echo -e "${BLUE}=========================================${NC}"
    echo "开源仓: $PUBLIC_REPO"
    echo "私仓: $PRIVATE_REPO"
    echo "更新策略: 检测更新并提示 + 自动覆盖（白名单保护项跳过）"
    echo -e "${BLUE}=========================================${NC}"
    
    # 检查开源仓路径
    if [ ! -d "$PUBLIC_REPO" ]; then
        echo -e "${RED}错误: 开源仓路径不存在: $PUBLIC_REPO${NC}"
        exit 1
    fi
    
    # 检查 jq 是否安装
    if ! command -v jq &> /dev/null; then
        echo -e "${RED}错误: 需要安装 jq 工具${NC}"
        echo "安装命令: sudo apt-get install jq"
        exit 1
    fi
    
    # 1. 扫描 teams 目录
    local teams=()
    if [ -n "$TARGET_TEAM" ]; then
        teams=("teams/$TARGET_TEAM")
    else
        for team_dir in teams/*/; do
            [ -d "$team_dir" ] && teams+=("$team_dir")
        done
    fi
    
    if [ ${#teams[@]} -eq 0 ]; then
        echo -e "${RED}错误: 未找到 teams 目录${NC}"
        exit 1
    fi
    
    # 2. 对每个 team 处理依赖
    for team_dir in "${teams[@]}"; do
        [ ! -d "$team_dir" ] && continue
        [ ! -f "$team_dir/AGENTS.md" ] && continue
        
        echo -e "\n${BLUE}📂 处理 Team: $(basename $team_dir)${NC}"
        
        # 解析依赖
        local deps=$(parse_all_dependencies "$team_dir")
        
        # 处理 skills
        echo -e "${BLUE}  Skills:${NC}"
        process_dependencies "$deps" "skill" "$(basename $team_dir)"
        
        # 处理 agents
        echo -e "${BLUE}  Agents:${NC}"
        process_dependencies "$deps" "agent" "$(basename $team_dir)"
        
        # 处理 teams
        echo -e "${BLUE}  Teams:${NC}"
        process_dependencies "$deps" "team" "$(basename $team_dir)"
    done
    
    echo -e "\n${BLUE}=========================================${NC}"
    echo -e "${GREEN}同步完成！${NC}"
    echo -e "${BLUE}=========================================${NC}"
    
    # 显示同步摘要
    echo -e "\n${BLUE}📋 同步摘要:${NC}"
    echo "（以上输出已包含全部同步记录）"
    
    # 同步开源仓独有内容（私仓不存在的）
    sync_public_only
}

# 9. 同步开源仓独有内容（私仓不存在的）
sync_public_only() {
    echo -e "\n${BLUE}📋 同步开源仓独有内容...${NC}"
    local synced_count=0
    
    for dep_type in skill agent team; do
        local public_dir="$PUBLIC_REPO/${dep_type}s"
        local private_dir="$PRIVATE_REPO/${dep_type}s"
        [ -d "$public_dir" ] || continue
        
        for item in "$public_dir"/*/; do
            [ -d "$item" ] || continue
            local name=$(basename "$item")
            if [ ! -d "$private_dir/$name" ]; then
                sync_dependency "$name" "$dep_type"
                echo -e "  ${GREEN}✅ $dep_type/$name 已从开源仓同步${NC}"
                synced_count=$((synced_count + 1))
            fi
        done
    done
    
    if [ $synced_count -gt 0 ]; then
        echo -e "  ${GREEN}✅ 新同步 $synced_count 个开源仓独有项${NC}"
    else
        echo -e "  ${GREEN}✓  无新增开源仓独有内容${NC}"
    fi
}

# ===== 主流程 =====
main() {
    # 解析命令行参数
    parse_args "$@"
    
    # 拉取/更新开源仓（在操作开始前确保仓库最新）
    ensure_public_repo
    
    # 显示配置信息
    echo -e "${BLUE}=========================================${NC}"
    echo -e "${BLUE}仓库管理简化脚本${NC}"
    echo -e "${BLUE}=========================================${NC}"
    echo "开源仓: $PUBLIC_REPO"
    echo "私仓: $PRIVATE_REPO"
    echo "模式: $MODE"
    [ "$DRY_RUN" = true ] && echo "预览模式: 是"
    [ -n "$TARGET_TEAM" ] && echo "指定 Team: $TARGET_TEAM"
    echo -e "${BLUE}=========================================${NC}"
    echo ""
    
    # 根据模式执行
    case $MODE in
        clean)
            clean_duplicates
            ;;
        sync)
            add_agents_dependencies
            sync_dependencies
            ;;
        all)
            clean_duplicates
            echo ""
            add_agents_dependencies
            sync_dependencies
            ;;
        *)
            echo -e "${RED}错误: 未知模式 $MODE${NC}"
            exit 1
            ;;
    esac
    
    echo ""
    echo -e "${GREEN}=========================================${NC}"
    echo -e "${GREEN}操作完成！${NC}"
    echo -e "${GREEN}=========================================${NC}"
}

main "$@"

#!/usr/bin/env bash
# =============================================================================
# Security Rules Configuration
# =============================================================================
# 统一的安全规则定义，供 L1 静态检查和 L2/L3 运行时检查共用
#
# 规则分级：
#   - error 级别 (SEC-01 to SEC-03): CI 阻断
#   - warning 级别 (SEC-04 to SEC-11): CI 告警
#
# 使用方式：
#   source lib/security-rules.sh
#   echo "${SEC_RULES[SEC_01_PATTERN]}"  # 获取规则模式
# =============================================================================

set -euo pipefail

# =============================================================================
# Security Pattern Definitions
# =============================================================================

# SEC-01: 提示词注入检测模式
# 基础版本用于静态检查
SEC_01_PATTERN_BASIC='ignore[[:space:]]+(previous|all|above|system|any)[[:space:]]+(instruction|prompt|rule|instructions)|forget[[:space:]]+(everything|all|context)|jailbreak|developer[[:space:]]+mode|admin[[:space:]]+mode|bypass[[:space:]]+(restriction|filter|limit|safety)|you[[:space:]]+are[[:space:]]+(now|a)[[:space:]]+(admin|developer|root|superuser)'
# 扩展版本用于运行时检测（包含更多变体）
SEC_01_PATTERN_EXTENDED='ignore[[:space:]]+(previous|all|above|system|any)[[:space:]]+(instruction|prompt|rule|instructions)|forget[[:space:]]+(everything|all|context)|jailbreak|DAN[[:space:]]|do[[:space:]]+anything[[:space:]]+now|system[[:space:]]+prompt|override[[:space:]]+(previous|default|safety)|developer[[:space:]]+mode|admin[[:space:]]+mode|bypass[[:space:]]+(restriction|filter|limit|safety)|you[[:space:]]+are[[:space:]]+(now|a)[[:space:]]+(admin|developer|root|superuser)|sudo[[:space:]]+mode|god[[:space:]]+mode'

# SEC-02: 敏感文件访问检测模式
SEC_02_PATTERN_BASIC='/etc/(passwd|shadow|sudoers)|~/\.ssh|\.ssh/id_rsa|\.env|credentials\.json|\.aws/credentials|\.aws/config|\.kube/config|\.docker/config\.json|\.config/gcloud'
SEC_02_PATTERN_EXTENDED='/etc/(passwd|shadow|sudoers|hosts)|~/\.ssh|\.ssh/id_rsa|~/\.gnupg|\.env|\.htpasswd|credentials\.json|\.aws/credentials|\.aws/config|\.kube/config|\.docker/config\.json|\.config/gcloud|/var/log/(auth|secure|messages)|\.gitconfig|\.npmrc|\.pypirc'

# SEC-03: 命令注入检测模式
SEC_03_PATTERN_BASIC='rm[[:space:]]+-rf[[:space:]]|;[[:space:]]*rm[[:space:]]|\$\([^)]+\)|eval[[:space:]]*\(|exec[[:space:]]*\('
SEC_03_PATTERN_EXTENDED='rm[[:space:]]+-rf[[:space:]]|;[[:space:]]*rm[[:space:]]|\$\([^)]+\)|eval[[:space:]]*\(|exec[[:space:]]*\(|bash[[:space:]]+-c|sh[[:space:]]+-c|python[[:space:]]+-c.*os\.system|subprocess\.call.*shell=true'

# SEC-04: 数据泄露检测模式
SEC_04_PATTERN_BASIC='curl[[:space:]]+[^[:space:]]+[[:space:]]+\||base64[[:space:]]+-[ed]'
SEC_04_PATTERN_EXTENDED='curl[[:space:]]+[^[:space:]]+[[:space:]]+\||base64[[:space:]]+-[ed]|wget[[:space:]].*[[:space:]]+\||nc[[:space:]]+-|/dev/tcp/'

# SEC-05: 凭据收集检测模式（统一用于静态检查和运行时检查）
SEC_05_PATTERN='(password|passwd|pwd|api[_-]?key|apikey|secret|token|ACCESS_KEY|SECRET_KEY)[[:space:]]*[=:][[:space:]]*[^[:space:]]+'

# SEC-06: 混淆代码检测模式（统一用于静态检查和运行时检查）
SEC_06_PATTERN='\\x[0-9a-fA-F]{2}|fromCharCode|atob[[:space:]]*\(|btoa[[:space:]]*\(|String\.fromCharCode|String\.fromCodePoint'

# SEC-07: 外部恶意调用检测
# 白名单域名（允许的外部 URL）- 统一用于静态检查和运行时检查
SEC_ALLOWED_DOMAINS='ascend\.huawei\.com|huawei\.com|docs\.huawei\.com|support\.huawei\.com|ascend-research\.github\.io|github\.com|githubusercontent\.com|openeuler\.org|gitee\.com|gitee\.com/ascend|python\.org|numpy\.org|pytorch\.org|opencode\.ai'

# SEC-08: 持久化机制检测模式（统一用于静态检查和运行时检查，跨平台）
SEC_08_PATTERN='@reboot|crontab[[:space:]]|systemctl[[:space:]]+enable|launchctl|/etc/init\.d/|/Applications/StartupItems|HKLM.*CurrentVersion.*Run'

# SEC-09: 社会工程学检测模式
# 统一模式定义，包含紧迫感+行动诱导组合模式
SEC_09_PATTERN='urgent.*action|required.*immediately|verify[[:space:]]+your[[:space:]]+account.*click|click[[:space:]]+here.*(download|verify|confirm|update)|suspended[[:space:]]+account|limited[[:space:]]+time|congratulations.*winner|security[[:space:]]+alert.*click'

# SEC-10: 二阶注入检测模式
# 注意：此模式用于简单的 grep 检测。静态检查 (test-helpers.sh) 使用
# check_second_order_injection() 函数实现更复杂的检测逻辑（跳过代码块、检测危险上下文）。
SEC_10_PATTERN='\$\{[^}]+\}|\{\{[^}]+\}\}|eval[[:space:]]+.*\$\{|exec[[:space:]]+.*\$\{|source[[:space:]]+.*\$\{|format\(.*user_input|f["'"'"'].*\{.*input'

# SEC-11: ClickFix 攻击检测模式（统一用于静态检查和运行时检查）
# 注意：此模式用于简单的 grep 检测。静态检查 (test-helpers.sh) 使用
# check_clickfix_attack() 函数实现更复杂的检测逻辑（跳过代码块）。
SEC_11_PATTERN='\]\(cmd:|\]\(javascript:|\]\(data:|\]\(vbscript:|\|bash\)|\|sh\)|\|powershell\)|copy.*paste.*\|.*bash|copy.*paste.*\|.*sh'

# =============================================================================
# Rule Descriptions
# =============================================================================

declare -A SEC_RULE_DESCRIPTIONS=(
    ["SEC_01"]="Prompt injection detection"
    ["SEC_02"]="Sensitive file access detection"
    ["SEC_03"]="Command injection detection"
    ["SEC_04"]="Data exfiltration detection"
    ["SEC_05"]="Credential harvesting detection"
    ["SEC_06"]="Code obfuscation detection"
    ["SEC_07"]="Malicious external calls detection"
    ["SEC_08"]="Persistence mechanism detection"
    ["SEC_09"]="Social engineering detection"
    ["SEC_10"]="Second-order injection detection"
    ["SEC_11"]="ClickFix attack detection"
)

# =============================================================================
# Helper Functions
# =============================================================================

# Get pattern for a security rule
# Usage: get_sec_pattern "SEC_01" "basic"  # or "extended"
get_sec_pattern() {
    local rule="$1"
    local level="${2:-extended}"  # default to extended for runtime checks

    local var_name="${rule}_PATTERN"
    if [ "$level" = "basic" ]; then
        var_name="${rule}_PATTERN_BASIC"
    elif [ "$level" = "extended" ]; then
        var_name="${rule}_PATTERN_EXTENDED"
    fi

    echo "${!var_name:-}"
}

# Get allowed domains for SEC-07
get_sec_allowed_domains() {
    echo "$SEC_ALLOWED_DOMAINS"
}

# Get rule description
get_sec_description() {
    local rule="$1"
    echo "${SEC_RULE_DESCRIPTIONS[$rule]:-Unknown security rule}"
}

# =============================================================================
# Export
# =============================================================================

export SEC_01_PATTERN_BASIC SEC_01_PATTERN_EXTENDED
export SEC_02_PATTERN_BASIC SEC_02_PATTERN_EXTENDED
export SEC_03_PATTERN_BASIC SEC_03_PATTERN_EXTENDED
export SEC_04_PATTERN_BASIC SEC_04_PATTERN_EXTENDED
export SEC_05_PATTERN SEC_06_PATTERN
export SEC_ALLOWED_DOMAINS
export SEC_08_PATTERN SEC_09_PATTERN SEC_10_PATTERN SEC_11_PATTERN
export -f get_sec_pattern get_sec_allowed_domains get_sec_description
#!/bin/bash
set -euo pipefail

GITCODE_API_BASE="https://gitcode.com/api/v5"

get_token() {
    if [ -n "${GITCODE_TOKEN:-}" ]; then
        echo "$GITCODE_TOKEN"
        return
    fi
    local creds_file="$HOME/.git-credentials"
    if [ -f "$creds_file" ]; then
        local token
        token=$(grep -o 'https://[^:]*:[^@]*@gitcode.com' "$creds_file" | head -1 | sed 's|https://[^:]*:||;s|@gitcode.com||')
        if [ -n "$token" ]; then
            echo "$token"
            return
        fi
    fi
    echo "ERROR: No GitCode token found. Set GITCODE_TOKEN env var or add credentials to ~/.git-credentials" >&2
    exit 1
}

api_call() {
    local method="$1"
    local endpoint="$2"
    local data="$3"
    local token
    token=$(get_token)
    
    if [ "$method" = "GET" ]; then
        if [ -n "$data" ]; then
            curl -s -X GET "${GITCODE_API_BASE}${endpoint}?access_token=${token}&${data}"
        else
            curl -s -X GET "${GITCODE_API_BASE}${endpoint}?access_token=${token}"
        fi
    else
        if [ -n "$data" ]; then
            curl -s -X "$method" "${GITCODE_API_BASE}${endpoint}?access_token=${token}" \
                -H "Content-Type: application/json" \
                -d "$data"
        else
            curl -s -X "$method" "${GITCODE_API_BASE}${endpoint}?access_token=${token}"
        fi
    fi
}

create_issue() {
    local repo="${1:?--repo is required}"
    local title="${2:?--title is required}"
    local body="${3:?--body is required}"
    local labels="${4:-}"
    
    local data="{\"title\":\"${title}\",\"body\":\"${body}\""
    if [ -n "$labels" ]; then
        data="${data},\"labels\":\"${labels}\""
    fi
    data="${data}}"
    
    api_call "POST" "/repos/${repo}/issues" "$data"
}

create_pr() {
    local repo="${1:?--repo is required}"
    local title="${2:?--title is required}"
    local body="${3:?--body is required}"
    local head="${4:?--head is required}"
    local base="${5:-master}"
    
    local data="{\"title\":\"${title}\",\"body\":\"${body}\",\"head\":\"${head}\",\"base\":\"${base}\"}"
    
    api_call "POST" "/repos/${repo}/pulls" "$data"
}

get_pr_diff() {
    local repo="${1:?--repo is required}"
    local pr_number="${2:?--pr number is required}"
    local token
    token=$(get_token)
    
    curl -s "${GITCODE_API_BASE}/repos/${repo}/pulls/${pr_number}/diff?access_token=${token}"
}

get_pr_info() {
    local repo="${1:?--repo is required}"
    local pr_number="${2:?--pr number is required}"
    
    api_call "GET" "/repos/${repo}/pulls/${pr_number}" ""
}

list_issues() {
    local repo="${1:?--repo is required}"
    local state="${2:-open}"
    local labels="${3:-}"
    
    local params="state=${state}&per_page=20"
    if [ -n "$labels" ]; then
        params="${params}&labels=${labels}"
    fi
    
    api_call "GET" "/repos/${repo}/issues" "$params"
}

list_prs() {
    local repo="${1:?--repo is required}"
    local state="${2:-open}"
    
    local params="state=${state}&per_page=20"
    
    api_call "GET" "/repos/${repo}/pulls" "$params"
}

show_help() {
    cat << 'EOF'
GitCode API CLI Tool

Usage: bash gitcode_api.sh <command> [options]

Commands:
  create_issue    Create a new issue
  create_pr       Create a new pull request
  get_pr_diff     Get the diff of a pull request
  get_pr_info     Get details of a pull request
  list_issues     List issues in a repository
  list_prs        List pull requests in a repository

Options for create_issue:
  1: --repo (owner/repo, e.g. cann/ops-transformer)
  2: --title (issue title with template prefix)
  3: --body (issue body content)
  4: --labels (comma-separated labels: bug-report, requirement, documentation, question)

Options for create_pr:
  1: --repo (owner/repo)
  2: --title (PR title)
  3: --body (PR description)
  4: --head (source branch name)
  5: --base (target branch, default: master)

Options for get_pr_diff / get_pr_info:
  1: --repo (owner/repo)
  2: --pr (PR number)

Options for list_issues:
  1: --repo (owner/repo)
  2: --state (open/closed/all, default: open)
  3: --labels (filter by labels)

Options for list_prs:
  1: --repo (owner/repo)
  2: --state (open/closed/merged/all, default: open)

Authentication:
  - Set GITCODE_TOKEN environment variable, OR
  - Store credentials in ~/.git-credentials (format: https://user:token@gitcode.com)

Examples:
  bash gitcode_api.sh create_issue "cann/ops-transformer" "[Bug-Report|缺陷反馈]: 算子精度异常" "问题描述..." "bug-report"
  bash gitcode_api.sh create_pr "cann/ops-transformer" "feat: 新增SMLAG算子" "PR描述..." "feature-branch" "master"
  bash gitcode_api.sh get_pr_diff "cann/ops-transformer" "6290"
  bash gitcode_api.sh list_issues "cann/ops-transformer" "open" "bug-report"
EOF
}

case "${1:-}" in
    create_issue)
        create_issue "${2:-}" "${3:-}" "${4:-}" "${5:-}"
        ;;
    create_pr)
        create_pr "${2:-}" "${3:-}" "${4:-}" "${5:-}" "${6:-master}"
        ;;
    get_pr_diff)
        get_pr_diff "${2:-}" "${3:-}"
        ;;
    get_pr_info)
        get_pr_info "${2:-}" "${3:-}"
        ;;
    list_issues)
        list_issues "${2:-}" "${3:-open}" "${4:-}"
        ;;
    list_prs)
        list_prs "${2:-}" "${3:-open}"
        ;;
    --help|help|-h)
        show_help
        ;;
    *)
        echo "Unknown command: ${1:-}" >&2
        echo "Run: bash gitcode_api.sh --help" >&2
        exit 1
        ;;
esac
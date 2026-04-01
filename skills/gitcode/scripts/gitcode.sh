#!/usr/bin/env bash
set -euo pipefail

API_BASE="https://api.gitcode.com/api/v5"

# ─── Global variables (set by main arg parser) ───
RAW=""
OWNER=""
REPO=""
PAGE=""
PER_PAGE=""
NUMBER=""
TITLE=""
BODY=""
HEAD=""
BASE=""
STATE=""
NAME=""
METHOD=""
ASSIGNEES=""
LABELS=""
PATH_PARAM=""
REF=""
SHA=""
KEYWORD=""
PRIVATE_FLAG=""
COLOR=""
MESSAGE=""
TARGET=""
DESCRIPTION=""
MERGE_METHOD=""
USERNAME=""
ORG=""
BRANCH_NAME=""
TAG_NAME=""

# ─── Utility Functions ───

check_token() {
  if [[ -z "${GITCODE_TOKEN:-}" ]]; then
    echo "ERROR: GITCODE_TOKEN is not set."
    echo ""
    echo "To configure:"
    echo "  1. Go to https://gitcode.com/profile/personal_access_tokens"
    echo "  2. Create a token with api scope"
    echo "  3. Export it:  export GITCODE_TOKEN='your_token_here'"
    exit 1
  fi
}

detect_repo() {
  local remote_url
  remote_url=$(git remote get-url origin 2>/dev/null) || true
  if [[ -z "$remote_url" ]]; then
    echo ""
    return
  fi
  # SSH: git@gitcode.com:owner/repo.git
  if [[ "$remote_url" =~ git@gitcode\.com:([^/]+)/([^/.]+)(\.git)?$ ]]; then
    echo "${BASH_REMATCH[1]}/${BASH_REMATCH[2]}"
    return
  fi
  # HTTPS: https://gitcode.com/owner/repo.git
  if [[ "$remote_url" =~ gitcode\.com/([^/]+)/([^/.]+)(\.git)?$ ]]; then
    echo "${BASH_REMATCH[1]}/${BASH_REMATCH[2]}"
    return
  fi
  echo ""
}

api_call() {
  local method="$1"
  local endpoint="$2"
  shift 2
  local data="${1:-}"

  local url="${API_BASE}${endpoint}"
  local -a curl_args=(
    -s
    -w $'\n%{http_code}'
    -H "PRIVATE-TOKEN: ${GITCODE_TOKEN}"
    --connect-timeout 10
    --max-time 30
  )

  case "$method" in
    POST|PUT|PATCH)
      curl_args+=(-X "$method" -H "Content-Type: application/json")
      if [[ -n "$data" ]]; then
        curl_args+=(-d "$data")
      fi
      ;;
    DELETE)
      curl_args+=(-X DELETE)
      ;;
    GET)
      # default method
      ;;
  esac

  curl "${curl_args[@]}" "$url"
}

format_json() {
  python3 -c "
import json, sys
try:
    data = json.load(sys.stdin)
    print(json.dumps(data, indent=2, ensure_ascii=False))
except Exception as e:
    print(f'JSON parse error: {e}', file=sys.stderr)
    sys.exit(1)
"
}

format_table() {
  local fields="$1"
  python3 << PYEOF
import json, sys

fields = json.loads('${fields}')
try:
    data = json.load(sys.stdin)
except Exception as e:
    print(f'JSON parse error: {e}', file=sys.stderr)
    sys.exit(1)

if not isinstance(data, list):
    data = [data]

if not data:
    print('(no results)')
    sys.exit(0)

# Calculate column widths
widths = {f: len(f) for f in fields}
rows = []
for item in data:
    row = {}
    for f in fields:
        val = item.get(f, '')
        if isinstance(val, dict):
            # For nested objects like user, extract login or name
            val = val.get('login', val.get('name', str(val)))
        if val is None:
            val = ''
        val = str(val)[:80]  # truncate long values
        row[f] = val
        widths[f] = max(widths[f], len(val))
    rows.append(row)

# Print header
header = '  '.join(f.upper().ljust(widths[f]) for f in fields)
print(header)
print('  '.join('-' * widths[f] for f in fields))

# Print rows
for row in rows:
    line = '  '.join(row[f].ljust(widths[f]) for f in fields)
    print(line)
PYEOF
}

resolve_owner_repo() {
  if [[ -z "$OWNER" ]] || [[ -z "$REPO" ]]; then
    local detected
    detected=$(detect_repo)
    if [[ -z "$detected" ]]; then
      echo "ERROR: Could not detect owner/repo from git remote."
      echo "Use --owner OWNER --repo REPO to specify explicitly."
      exit 1
    fi
    if [[ -z "$OWNER" ]]; then
      OWNER="${detected%%/*}"
    fi
    if [[ -z "$REPO" ]]; then
      REPO="${detected##*/}"
    fi
  fi
}

# ─── Parse response into body and http_code ───
parse_response() {
  local response="$1"
  RESP_BODY=$(printf '%s' "$response" | sed '$d')
  RESP_CODE=$(printf '%s' "$response" | tail -1)
}

check_http_error() {
  if [[ -z "$RESP_CODE" ]]; then
    echo "ERROR: No HTTP response received (network failure?)"
    return 1
  fi
  if [[ "$RESP_CODE" -ge 400 ]]; then
    echo "ERROR: HTTP $RESP_CODE"
    echo "$RESP_BODY" | format_json 2>/dev/null || echo "$RESP_BODY"
    return 1
  fi
}

output_result() {
  if [[ -n "$RAW" ]]; then
    echo "$RESP_BODY" | format_json
  else
    if [[ $# -ge 1 ]]; then
      echo "$RESP_BODY" | format_table "$1"
    else
      echo "$RESP_BODY" | format_json
    fi
  fi
}

# Helper: build JSON with required + optional keys
# Usage: build_json_req "key1,key2" "opt1,opt2"
# Reads from _key1, _key2, etc. env vars
build_json_ro() {
  local required="$1"
  local optional="${2:-}"
  python3 << PYEOF
import json, os
d = {}
for key in '${required}'.split(','):
    key = key.strip()
    if not key: continue
    d[key] = os.environ.get('_' + key, '')
for key in '${optional}'.split(','):
    key = key.strip()
    if not key: continue
    v = os.environ.get('_' + key, '')
    if v:
        d[key] = v
print(json.dumps(d))
PYEOF
}

# ─── Resource Commands ───

cmd_pr() {
  local action="${1:-help}"

  case "$action" in
    list)
      resolve_owner_repo
      local endpoint="/repos/${OWNER}/${REPO}/pulls"
      local sep="?"
      if [[ -n "$STATE" ]]; then endpoint+="${sep}state=${STATE}"; sep="&"; fi
      if [[ -n "$PAGE" ]]; then endpoint+="${sep}page=${PAGE}"; sep="&"; fi
      if [[ -n "$PER_PAGE" ]]; then endpoint+="${sep}per_page=${PER_PAGE}"; sep="&"; fi
      local response
      response=$(api_call GET "$endpoint")
      parse_response "$response"
      check_http_error || return 1
      output_result '["number","title","state","user"]'
      ;;
    create)
      resolve_owner_repo
      if [[ -z "$TITLE" ]]; then echo "ERROR: --title is required"; return 1; fi
      if [[ -z "$HEAD" ]]; then echo "ERROR: --head is required"; return 1; fi
      if [[ -z "$BASE" ]]; then echo "ERROR: --base is required"; return 1; fi
      local json_data
      json_data=$(export _title="$TITLE" _head="$HEAD" _base="$BASE" _body="$BODY"; build_json_ro "title,head,base" "body")
      local response
      response=$(api_call POST "/repos/${OWNER}/${REPO}/pulls" "$json_data")
      parse_response "$response"
      check_http_error || return 1
      echo "PR created successfully!"
      output_result
      ;;
    get)
      resolve_owner_repo
      if [[ -z "$NUMBER" ]]; then echo "ERROR: --number is required"; return 1; fi
      local response
      response=$(api_call GET "/repos/${OWNER}/${REPO}/pulls/${NUMBER}")
      parse_response "$response"
      check_http_error || return 1
      output_result
      ;;
    update)
      resolve_owner_repo
      if [[ -z "$NUMBER" ]]; then echo "ERROR: --number is required"; return 1; fi
      local json_data
      json_data=$(export _title="$TITLE" _state="$STATE" _body="$BODY"; build_json_ro "" "title,state,body")
      local response
      response=$(api_call PATCH "/repos/${OWNER}/${REPO}/pulls/${NUMBER}" "$json_data")
      parse_response "$response"
      check_http_error || return 1
      echo "PR #${NUMBER} updated."
      output_result
      ;;
    merge)
      resolve_owner_repo
      if [[ -z "$NUMBER" ]]; then echo "ERROR: --number is required"; return 1; fi
      local json_data="{}"
      if [[ -n "$MERGE_METHOD" ]]; then
        json_data=$(export _merge_method="$MERGE_METHOD"; build_json_ro "merge_method" "")
      fi
      local response
      response=$(api_call PUT "/repos/${OWNER}/${REPO}/pulls/${NUMBER}/merge" "$json_data")
      parse_response "$response"
      check_http_error || return 1
      echo "PR #${NUMBER} merged successfully!"
      ;;
    comments)
      resolve_owner_repo
      if [[ -z "$NUMBER" ]]; then echo "ERROR: --number is required"; return 1; fi
      local response
      response=$(api_call GET "/repos/${OWNER}/${REPO}/pulls/${NUMBER}/comments")
      parse_response "$response"
      check_http_error || return 1
      output_result '["id","body","user"]'
      ;;
    comment)
      resolve_owner_repo
      if [[ -z "$NUMBER" ]]; then echo "ERROR: --number is required"; return 1; fi
      if [[ -z "$BODY" ]]; then echo "ERROR: --body is required"; return 1; fi
      local json_data
      json_data=$(export _body="$BODY"; build_json_ro "body" "")
      local response
      response=$(api_call POST "/repos/${OWNER}/${REPO}/pulls/${NUMBER}/comments" "$json_data")
      parse_response "$response"
      check_http_error || return 1
      echo "Comment added to PR #${NUMBER}."
      output_result
      ;;
    files)
      resolve_owner_repo
      if [[ -z "$NUMBER" ]]; then echo "ERROR: --number is required"; return 1; fi
      local response
      response=$(api_call GET "/repos/${OWNER}/${REPO}/pulls/${NUMBER}/files")
      parse_response "$response"
      check_http_error || return 1
      output_result '["filename","status","additions","deletions"]'
      ;;
    reviewers)
      resolve_owner_repo
      if [[ -z "$NUMBER" ]]; then echo "ERROR: --number is required"; return 1; fi
      if [[ -z "$ASSIGNEES" ]]; then echo "ERROR: --assignees is required"; return 1; fi
      local json_data
      json_data=$(export _ASSIGNEES="$ASSIGNEES"; python3 -c "
import json, os
assignees = os.environ['_ASSIGNEES'].split(',')
print(json.dumps({'assignees': assignees}))
")
      local response
      response=$(api_call POST "/repos/${OWNER}/${REPO}/pulls/${NUMBER}/assignees" "$json_data")
      parse_response "$response"
      check_http_error || return 1
      echo "Reviewers assigned to PR #${NUMBER}."
      output_result
      ;;
    labels)
      resolve_owner_repo
      if [[ -z "$NUMBER" ]]; then echo "ERROR: --number is required"; return 1; fi
      if [[ -n "$LABELS" ]]; then
        # Add labels
        local json_data
        json_data=$(export _LABELS="$LABELS"; python3 -c "
import json, os
labels = os.environ['_LABELS'].split(',')
print(json.dumps(labels))
")
        local response
        response=$(api_call POST "/repos/${OWNER}/${REPO}/pulls/${NUMBER}/labels" "$json_data")
        parse_response "$response"
        check_http_error || return 1
        echo "Labels added to PR #${NUMBER}."
        output_result
      else
        # List labels
        local response
        response=$(api_call GET "/repos/${OWNER}/${REPO}/pulls/${NUMBER}/labels")
        parse_response "$response"
        check_http_error || return 1
        output_result '["name","color"]'
      fi
      ;;
    help|--help)
      echo "Usage: gitcode pr <action> [options]"
      echo ""
      echo "Actions:"
      echo "  list       List pull requests (--state, --page, --per_page)"
      echo "  create     Create a PR (--title, --head, --base, --body)"
      echo "  get        Get a PR (--number)"
      echo "  update     Update a PR (--number, --title, --state, --body)"
      echo "  merge      Merge a PR (--number, --merge_method)"
      echo "  comments   List PR comments (--number)"
      echo "  comment    Add a comment (--number, --body)"
      echo "  files      List changed files (--number)"
      echo "  reviewers  Assign reviewers (--number, --assignees user1,user2)"
      echo "  labels     List/add labels (--number, --labels label1,label2)"
      echo "  help       Show this help"
      ;;
    *)
      echo "Unknown pr action: $action"
      echo "Run 'gitcode pr help' for usage."
      return 1
      ;;
  esac
}

cmd_repo() {
  local action="${1:-help}"

  case "$action" in
    get)
      resolve_owner_repo
      local response
      response=$(api_call GET "/repos/${OWNER}/${REPO}")
      parse_response "$response"
      check_http_error || return 1
      output_result
      ;;
    list)
      local target="${OWNER:-}"
      if [[ -z "$target" ]]; then
        local detected
        detected=$(detect_repo)
        target="${detected%%/*}"
      fi
      if [[ -z "$target" ]]; then
        echo "ERROR: --owner is required"
        return 1
      fi
      local endpoint="/users/${target}/repos"
      local sep="?"
      if [[ -n "$PAGE" ]]; then endpoint+="${sep}page=${PAGE}"; sep="&"; fi
      if [[ -n "$PER_PAGE" ]]; then endpoint+="${sep}per_page=${PER_PAGE}"; sep="&"; fi
      local response
      response=$(api_call GET "$endpoint")
      parse_response "$response"
      check_http_error || return 1
      output_result '["full_name","private","description"]'
      ;;
    create)
      if [[ -z "$NAME" ]]; then echo "ERROR: --name is required"; return 1; fi
      local json_data
      json_data=$(export _name="$NAME" _description="$DESCRIPTION" _private="$PRIVATE_FLAG"; python3 -c "
import json, os
d = {'name': os.environ['_name']}
if os.environ.get('_private'): d['private'] = True
desc = os.environ.get('_description', '')
if desc: d['description'] = desc
print(json.dumps(d))
")
      local response
      response=$(api_call POST "/user/repos" "$json_data")
      parse_response "$response"
      check_http_error || return 1
      echo "Repository created successfully!"
      output_result
      ;;
    fork)
      resolve_owner_repo
      local response
      response=$(api_call POST "/repos/${OWNER}/${REPO}/forks" "{}")
      parse_response "$response"
      check_http_error || return 1
      echo "Repository forked successfully!"
      output_result
      ;;
    contents)
      resolve_owner_repo
      local path="${PATH_PARAM:-}"
      if [[ -z "$path" ]]; then echo "ERROR: --path is required"; return 1; fi
      local endpoint="/repos/${OWNER}/${REPO}/contents/${path}"
      if [[ -n "$REF" ]]; then endpoint+="?ref=${REF}"; fi
      local response
      response=$(api_call GET "$endpoint")
      parse_response "$response"
      check_http_error || return 1
      output_result
      ;;
    tree)
      resolve_owner_repo
      if [[ -z "$SHA" ]]; then echo "ERROR: --sha is required"; return 1; fi
      local response
      response=$(api_call GET "/repos/${OWNER}/${REPO}/git/trees/${SHA}")
      parse_response "$response"
      check_http_error || return 1
      output_result
      ;;
    help|--help)
      echo "Usage: gitcode repo <action> [options]"
      echo ""
      echo "Actions:"
      echo "  get        Get repo info (--owner, --repo)"
      echo "  list       List user repos (--owner, --page, --per_page)"
      echo "  create     Create a repo (--name, --private, --description)"
      echo "  fork       Fork a repo (--owner, --repo)"
      echo "  contents   Get file contents (--path, --ref)"
      echo "  tree       Get directory tree (--sha)"
      echo "  help       Show this help"
      ;;
    *)
      echo "Unknown repo action: $action"
      echo "Run 'gitcode repo help' for usage."
      return 1
      ;;
  esac
}

cmd_branch() {
  local action="${1:-help}"

  case "$action" in
    list)
      resolve_owner_repo
      local response
      response=$(api_call GET "/repos/${OWNER}/${REPO}/branches")
      parse_response "$response"
      check_http_error || return 1
      output_result '["name","protected"]'
      ;;
    get)
      resolve_owner_repo
      if [[ -z "$NAME" ]]; then echo "ERROR: --name is required"; return 1; fi
      local response
      response=$(api_call GET "/repos/${OWNER}/${REPO}/branches/${NAME}")
      parse_response "$response"
      check_http_error || return 1
      output_result
      ;;
    create)
      resolve_owner_repo
      if [[ -z "$BRANCH_NAME" ]] && [[ -z "$NAME" ]]; then
        echo "ERROR: --branch_name (or --name) is required"
        return 1
      fi
      local bname="${BRANCH_NAME:-$NAME}"
      if [[ -z "$REF" ]]; then echo "ERROR: --ref is required"; return 1; fi
      local json_data
      json_data=$(export _branch_name="$bname" _ref="$REF"; build_json_ro "branch_name,ref" "")
      local response
      response=$(api_call POST "/repos/${OWNER}/${REPO}/branches" "$json_data")
      parse_response "$response"
      check_http_error || return 1
      echo "Branch '${bname}' created."
      output_result
      ;;
    delete)
      resolve_owner_repo
      if [[ -z "$NAME" ]]; then echo "ERROR: --name is required"; return 1; fi
      local response
      response=$(api_call DELETE "/repos/${OWNER}/${REPO}/branches/${NAME}")
      parse_response "$response"
      check_http_error || return 1
      echo "Branch '${NAME}' deleted."
      ;;
    help|--help)
      echo "Usage: gitcode branch <action> [options]"
      echo ""
      echo "Actions:"
      echo "  list       List branches"
      echo "  get        Get branch details (--name)"
      echo "  create     Create a branch (--branch_name, --ref)"
      echo "  delete     Delete a branch (--name)"
      echo "  help       Show this help"
      ;;
    *)
      echo "Unknown branch action: $action"
      echo "Run 'gitcode branch help' for usage."
      return 1
      ;;
  esac
}

cmd_issue() {
  local action="${1:-help}"

  case "$action" in
    list)
      resolve_owner_repo
      local endpoint="/repos/${OWNER}/${REPO}/issues"
      local sep="?"
      if [[ -n "$STATE" ]]; then endpoint+="${sep}state=${STATE}"; sep="&"; fi
      if [[ -n "$PAGE" ]]; then endpoint+="${sep}page=${PAGE}"; sep="&"; fi
      if [[ -n "$PER_PAGE" ]]; then endpoint+="${sep}per_page=${PER_PAGE}"; sep="&"; fi
      local response
      response=$(api_call GET "$endpoint")
      parse_response "$response"
      check_http_error || return 1
      output_result '["number","title","state"]'
      ;;
    create)
      resolve_owner_repo
      if [[ -z "$TITLE" ]]; then echo "ERROR: --title is required"; return 1; fi
      local json_data
      json_data=$(export _title="$TITLE" _repo="$REPO" _body="$BODY"; build_json_ro "title,repo" "body")
      local response
      response=$(api_call POST "/repos/${OWNER}/issues" "$json_data")
      parse_response "$response"
      check_http_error || return 1
      echo "Issue created successfully!"
      output_result
      ;;
    get)
      resolve_owner_repo
      if [[ -z "$NUMBER" ]]; then echo "ERROR: --number is required"; return 1; fi
      local response
      response=$(api_call GET "/repos/${OWNER}/${REPO}/issues/${NUMBER}")
      parse_response "$response"
      check_http_error || return 1
      output_result
      ;;
    update)
      resolve_owner_repo
      if [[ -z "$NUMBER" ]]; then echo "ERROR: --number is required"; return 1; fi
      local json_data
      json_data=$(export _repo="$REPO" _title="$TITLE" _state="$STATE" _body="$BODY"; build_json_ro "repo" "title,state,body")
      local response
      response=$(api_call PATCH "/repos/${OWNER}/issues/${NUMBER}" "$json_data")
      parse_response "$response"
      check_http_error || return 1
      echo "Issue #${NUMBER} updated."
      output_result
      ;;
    comments)
      resolve_owner_repo
      if [[ -z "$NUMBER" ]]; then echo "ERROR: --number is required"; return 1; fi
      local response
      response=$(api_call GET "/repos/${OWNER}/${REPO}/issues/${NUMBER}/comments")
      parse_response "$response"
      check_http_error || return 1
      output_result '["id","body","user"]'
      ;;
    comment)
      resolve_owner_repo
      if [[ -z "$NUMBER" ]]; then echo "ERROR: --number is required"; return 1; fi
      if [[ -z "$BODY" ]]; then echo "ERROR: --body is required"; return 1; fi
      local json_data
      json_data=$(export _body="$BODY"; build_json_ro "body" "")
      local response
      response=$(api_call POST "/repos/${OWNER}/${REPO}/issues/${NUMBER}/comments" "$json_data")
      parse_response "$response"
      check_http_error || return 1
      echo "Comment added to issue #${NUMBER}."
      output_result
      ;;
    help|--help)
      echo "Usage: gitcode issue <action> [options]"
      echo ""
      echo "Actions:"
      echo "  list       List issues (--state, --page, --per_page)"
      echo "  create     Create an issue (--title, --body)"
      echo "  get        Get an issue (--number)"
      echo "  update     Update an issue (--number, --title, --state, --body)"
      echo "  comments   List issue comments (--number)"
      echo "  comment    Add a comment (--number, --body)"
      echo "  help       Show this help"
      ;;
    *)
      echo "Unknown issue action: $action"
      echo "Run 'gitcode issue help' for usage."
      return 1
      ;;
  esac
}

cmd_commit() {
  local action="${1:-help}"

  case "$action" in
    list)
      resolve_owner_repo
      local endpoint="/repos/${OWNER}/${REPO}/commits"
      local sep="?"
      if [[ -n "$SHA" ]]; then endpoint+="${sep}sha=${SHA}"; sep="&"; fi
      if [[ -n "$PAGE" ]]; then endpoint+="${sep}page=${PAGE}"; sep="&"; fi
      if [[ -n "$PER_PAGE" ]]; then endpoint+="${sep}per_page=${PER_PAGE}"; sep="&"; fi
      local response
      response=$(api_call GET "$endpoint")
      parse_response "$response"
      check_http_error || return 1
      output_result '["sha","commit"]'
      ;;
    get)
      resolve_owner_repo
      if [[ -z "$SHA" ]]; then echo "ERROR: --sha is required"; return 1; fi
      local response
      response=$(api_call GET "/repos/${OWNER}/${REPO}/commits/${SHA}")
      parse_response "$response"
      check_http_error || return 1
      output_result
      ;;
    help|--help)
      echo "Usage: gitcode commit <action> [options]"
      echo ""
      echo "Actions:"
      echo "  list       List commits (--sha branch/ref, --page, --per_page)"
      echo "  get        Get a commit (--sha)"
      echo "  help       Show this help"
      ;;
    *)
      echo "Unknown commit action: $action"
      echo "Run 'gitcode commit help' for usage."
      return 1
      ;;
  esac
}

cmd_tag() {
  local action="${1:-help}"

  case "$action" in
    list)
      resolve_owner_repo
      local response
      response=$(api_call GET "/repos/${OWNER}/${REPO}/tags")
      parse_response "$response"
      check_http_error || return 1
      output_result '["name","commit"]'
      ;;
    create)
      resolve_owner_repo
      if [[ -z "$TAG_NAME" ]] && [[ -z "$NAME" ]]; then
        echo "ERROR: --tag_name (or --name) is required"
        return 1
      fi
      local tname="${TAG_NAME:-$NAME}"
      local json_data
      json_data=$(export _tag_name="$tname" _message="$MESSAGE" _target="$TARGET"; build_json_ro "tag_name" "message,target")
      local response
      response=$(api_call POST "/repos/${OWNER}/${REPO}/tags" "$json_data")
      parse_response "$response"
      check_http_error || return 1
      echo "Tag '${tname}' created."
      output_result
      ;;
    delete)
      resolve_owner_repo
      if [[ -z "$NAME" ]] && [[ -z "$TAG_NAME" ]]; then
        echo "ERROR: --name (or --tag_name) is required"
        return 1
      fi
      local tname="${TAG_NAME:-$NAME}"
      local response
      response=$(api_call DELETE "/repos/${OWNER}/${REPO}/tags/${tname}")
      parse_response "$response"
      check_http_error || return 1
      echo "Tag '${tname}' deleted."
      ;;
    help|--help)
      echo "Usage: gitcode tag <action> [options]"
      echo ""
      echo "Actions:"
      echo "  list       List tags"
      echo "  create     Create a tag (--tag_name, --message, --target)"
      echo "  delete     Delete a tag (--name)"
      echo "  help       Show this help"
      ;;
    *)
      echo "Unknown tag action: $action"
      echo "Run 'gitcode tag help' for usage."
      return 1
      ;;
  esac
}

cmd_label() {
  local action="${1:-help}"

  case "$action" in
    list)
      resolve_owner_repo
      local response
      response=$(api_call GET "/repos/${OWNER}/${REPO}/labels")
      parse_response "$response"
      check_http_error || return 1
      output_result '["name","color"]'
      ;;
    create)
      resolve_owner_repo
      if [[ -z "$NAME" ]]; then echo "ERROR: --name is required"; return 1; fi
      if [[ -z "$COLOR" ]]; then echo "ERROR: --color is required"; return 1; fi
      local json_data
      json_data=$(export _name="$NAME" _color="$COLOR"; build_json_ro "name,color" "")
      local response
      response=$(api_call POST "/repos/${OWNER}/${REPO}/labels" "$json_data")
      parse_response "$response"
      check_http_error || return 1
      echo "Label '${NAME}' created."
      output_result
      ;;
    delete)
      resolve_owner_repo
      if [[ -z "$NAME" ]]; then echo "ERROR: --name is required"; return 1; fi
      local response
      response=$(api_call DELETE "/repos/${OWNER}/${REPO}/labels/${NAME}")
      parse_response "$response"
      check_http_error || return 1
      echo "Label '${NAME}' deleted."
      ;;
    help|--help)
      echo "Usage: gitcode label <action> [options]"
      echo ""
      echo "Actions:"
      echo "  list       List labels"
      echo "  create     Create a label (--name, --color)"
      echo "  delete     Delete a label (--name)"
      echo "  help       Show this help"
      ;;
    *)
      echo "Unknown label action: $action"
      echo "Run 'gitcode label help' for usage."
      return 1
      ;;
  esac
}

cmd_user() {
  local action="${1:-help}"

  case "$action" in
    me)
      local response
      response=$(api_call GET "/user")
      parse_response "$response"
      check_http_error || return 1
      output_result
      ;;
    get)
      if [[ -z "$USERNAME" ]] && [[ -z "$NAME" ]]; then
        echo "ERROR: --username (or --name) is required"
        return 1
      fi
      local uname="${USERNAME:-$NAME}"
      local response
      response=$(api_call GET "/users/${uname}")
      parse_response "$response"
      check_http_error || return 1
      output_result
      ;;
    help|--help)
      echo "Usage: gitcode user <action> [options]"
      echo ""
      echo "Actions:"
      echo "  me         Get authenticated user info"
      echo "  get        Get a user (--username or --name)"
      echo "  help       Show this help"
      ;;
    *)
      echo "Unknown user action: $action"
      echo "Run 'gitcode user help' for usage."
      return 1
      ;;
  esac
}

cmd_org() {
  local action="${1:-help}"

  case "$action" in
    list)
      local response
      response=$(api_call GET "/user/orgs")
      parse_response "$response"
      check_http_error || return 1
      output_result '["login","description"]'
      ;;
    repos)
      if [[ -z "$ORG" ]] && [[ -z "$NAME" ]]; then
        echo "ERROR: --org (or --name) is required"
        return 1
      fi
      local orgname="${ORG:-$NAME}"
      local endpoint="/orgs/${orgname}/repos"
      local sep="?"
      if [[ -n "$PAGE" ]]; then endpoint+="${sep}page=${PAGE}"; sep="&"; fi
      if [[ -n "$PER_PAGE" ]]; then endpoint+="${sep}per_page=${PER_PAGE}"; sep="&"; fi
      local response
      response=$(api_call GET "$endpoint")
      parse_response "$response"
      check_http_error || return 1
      output_result '["full_name","private","description"]'
      ;;
    help|--help)
      echo "Usage: gitcode org <action> [options]"
      echo ""
      echo "Actions:"
      echo "  list       List your organizations"
      echo "  repos      List org repos (--org or --name, --page, --per_page)"
      echo "  help       Show this help"
      ;;
    *)
      echo "Unknown org action: $action"
      echo "Run 'gitcode org help' for usage."
      return 1
      ;;
  esac
}

cmd_search() {
  local action="${1:-help}"

  case "$action" in
    repos)
      if [[ -z "$KEYWORD" ]]; then echo "ERROR: --keyword is required"; return 1; fi
      local encoded_keyword
      encoded_keyword=$(python3 -c "import urllib.parse; print(urllib.parse.quote('${KEYWORD}'))")
      local endpoint="/search/repositories?q=${encoded_keyword}"
      if [[ -n "$PAGE" ]]; then endpoint+="&page=${PAGE}"; fi
      if [[ -n "$PER_PAGE" ]]; then endpoint+="&per_page=${PER_PAGE}"; fi
      local response
      response=$(api_call GET "$endpoint")
      parse_response "$response"
      check_http_error || return 1
      output_result '["full_name","description","stargazers_count"]'
      ;;
    issues)
      if [[ -z "$KEYWORD" ]]; then echo "ERROR: --keyword is required"; return 1; fi
      local encoded_keyword
      encoded_keyword=$(python3 -c "import urllib.parse; print(urllib.parse.quote('${KEYWORD}'))")
      local endpoint="/search/issues?q=${encoded_keyword}"
      if [[ -n "$PAGE" ]]; then endpoint+="&page=${PAGE}"; fi
      if [[ -n "$PER_PAGE" ]]; then endpoint+="&per_page=${PER_PAGE}"; fi
      local response
      response=$(api_call GET "$endpoint")
      parse_response "$response"
      check_http_error || return 1
      output_result '["number","title","state"]'
      ;;
    help|--help)
      echo "Usage: gitcode search <action> [options]"
      echo ""
      echo "Actions:"
      echo "  repos      Search repositories (--keyword)"
      echo "  issues     Search issues (--keyword)"
      echo "  help       Show this help"
      ;;
    *)
      echo "Unknown search action: $action"
      echo "Run 'gitcode search help' for usage."
      return 1
      ;;
  esac
}

# ─── Help ───

show_help() {
  cat << 'HELPEOF'
GitCode CLI - Interact with GitCode platform via REST API v5

Usage: gitcode <resource> <action> [options]

Resources:
  pr         Pull requests (list, create, get, update, merge, comments, comment, files, reviewers, labels)
  repo       Repositories (get, list, create, fork, contents, tree)
  branch     Branches (list, get, create, delete)
  issue      Issues (list, create, get, update, comments, comment)
  commit     Commits (list, get)
  tag        Tags (list, create, delete)
  label      Labels (list, create, delete)
  user       Users (me, get)
  org        Organizations (list, repos)
  search     Search (repos, issues)

Global Options:
  --owner OWNER        Repository owner
  --repo REPO          Repository name
  --raw                Output full JSON response
  --page N             Page number for pagination
  --per_page N         Items per page

Common Options:
  --number N           PR/Issue number
  --title TEXT         Title for create/update
  --body TEXT          Body/description text
  --head BRANCH        Source branch (PR create)
  --base BRANCH        Target branch (PR create)
  --state STATE        Filter by state (open/closed/merged)
  --name NAME          Name (branch, label, tag, user)
  --sha SHA            Commit SHA or ref
  --path PATH          File path (repo contents)
  --ref REF            Git ref (branch/tag/sha)
  --assignees U1,U2    Comma-separated assignees
  --labels L1,L2       Comma-separated labels
  --keyword TEXT       Search keyword
  --private            Create private repo
  --color HEX          Label color (e.g., ff0000)
  --message TEXT       Tag message
  --target REF         Tag target ref
  --description TEXT   Repository description
  --merge_method M     Merge method (merge/squash/rebase)
  --username USER      Username for user lookup
  --org ORG            Organization name
  --branch_name NAME   Branch name for create
  --tag_name NAME      Tag name for create

Environment:
  GITCODE_TOKEN        Personal access token (required)

Examples:
  gitcode pr list --state open
  gitcode pr create --title "Fix bug" --head feature --base master
  gitcode pr merge --number 42
  gitcode issue create --title "Bug report" --body "Description here"
  gitcode repo get
  gitcode branch list
  gitcode user me
  gitcode search repos --keyword "ascend"

Run 'gitcode <resource> help' for resource-specific help.
HELPEOF
}

# ─── Main ───

main() {
  if [[ $# -eq 0 ]]; then
    show_help
    exit 0
  fi

  # First arg is resource (or help/--help)
  local resource="$1"
  shift

  if [[ "$resource" == "help" ]] || [[ "$resource" == "--help" ]] || [[ "$resource" == "-h" ]]; then
    show_help
    exit 0
  fi

  # Second arg is action
  local action="${1:-help}"
  if [[ $# -gt 0 ]]; then
    shift
  fi

  # Parse remaining --key value args
  while [[ $# -gt 0 ]]; do
    case "$1" in
      --raw)          RAW="true"; shift ;;
      --owner)        OWNER="$2"; shift 2 ;;
      --repo)         REPO="$2"; shift 2 ;;
      --page)         PAGE="$2"; shift 2 ;;
      --per_page)     PER_PAGE="$2"; shift 2 ;;
      --number)       NUMBER="$2"; shift 2 ;;
      --title)        TITLE="$2"; shift 2 ;;
      --body)         BODY="$2"; shift 2 ;;
      --head)         HEAD="$2"; shift 2 ;;
      --base)         BASE="$2"; shift 2 ;;
      --state)        STATE="$2"; shift 2 ;;
      --name)         NAME="$2"; shift 2 ;;
      --method)       METHOD="$2"; shift 2 ;;
      --assignees)    ASSIGNEES="$2"; shift 2 ;;
      --labels)       LABELS="$2"; shift 2 ;;
      --path)         PATH_PARAM="$2"; shift 2 ;;
      --ref)          REF="$2"; shift 2 ;;
      --sha)          SHA="$2"; shift 2 ;;
      --keyword)      KEYWORD="$2"; shift 2 ;;
      --private)      PRIVATE_FLAG="true"; shift ;;
      --color)        COLOR="$2"; shift 2 ;;
      --message)      MESSAGE="$2"; shift 2 ;;
      --target)       TARGET="$2"; shift 2 ;;
      --description)  DESCRIPTION="$2"; shift 2 ;;
      --merge_method) MERGE_METHOD="$2"; shift 2 ;;
      --username)     USERNAME="$2"; shift 2 ;;
      --org)          ORG="$2"; shift 2 ;;
      --branch_name)  BRANCH_NAME="$2"; shift 2 ;;
      --tag_name)     TAG_NAME="$2"; shift 2 ;;
      --help|-h)      action="help"; shift ;;
      *)
        echo "Unknown option: $1"
        exit 1
        ;;
    esac
  done

  if [[ "$action" != "help" && "$action" != "--help" ]]; then
    check_token
  fi

  case "$resource" in
    pr|pull|pulls)      cmd_pr "$action" ;;
    repo|repos)         cmd_repo "$action" ;;
    branch|branches)    cmd_branch "$action" ;;
    issue|issues)       cmd_issue "$action" ;;
    commit|commits)     cmd_commit "$action" ;;
    tag|tags)           cmd_tag "$action" ;;
    label|labels)       cmd_label "$action" ;;
    user|users)         cmd_user "$action" ;;
    org|orgs)           cmd_org "$action" ;;
    search)             cmd_search "$action" ;;
    *)
      echo "Unknown resource: $resource"
      echo "Run 'gitcode help' for usage."
      exit 1
      ;;
  esac
}

main "$@"

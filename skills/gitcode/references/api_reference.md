# GitCode API v5 Reference

Base URL: `https://api.gitcode.com/api/v5`
Authentication: `PRIVATE-TOKEN: {token}` header

---

## Pull Requests

| Method | Endpoint | Description | Required Params | Optional Params |
|--------|----------|-------------|-----------------|-----------------|
| GET | /repos/{owner}/{repo}/pulls | List PRs | owner, repo | state, page, per_page |
| POST | /repos/{owner}/{repo}/pulls | Create PR | owner, repo, title*, head*, base* | body |
| GET | /repos/{owner}/{repo}/pulls/{number} | Get single PR | owner, repo, number | — |
| PATCH | /repos/{owner}/{repo}/pulls/{number} | Update PR | owner, repo, number | title, state, body |
| PUT | /repos/{owner}/{repo}/pulls/{number}/merge | Merge PR | owner, repo, number | merge_method |
| GET | /repos/{owner}/{repo}/pulls/{number}/merge | Check if merged | owner, repo, number | — |
| GET | /repos/{owner}/{repo}/pulls/{number}/comments | List PR comments | owner, repo, number | comment_type, page, per_page |
| POST | /repos/{owner}/{repo}/pulls/{number}/comments | Add PR comment | owner, repo, number, body* | path, position |
| GET | /repos/{owner}/{repo}/pulls/comments/{id} | Get single comment | owner, repo, id | — |
| PATCH | /repos/{owner}/{repo}/pulls/comments/{id} | Edit comment | owner, repo, id, body* | — |
| DELETE | /repos/{owner}/{repo}/pulls/comments/{id} | Delete comment | owner, repo, id | — |
| GET | /repos/{owner}/{repo}/pulls/{number}/files | List changed files | owner, repo, number | — |
| GET | /repos/{owner}/{repo}/pulls/{number}/files.json | Detailed file changes | owner, repo, number | — |
| GET | /repos/{owner}/{repo}/pulls/{number}/commits | List PR commits | owner, repo, number | — |
| POST | /repos/{owner}/{repo}/pulls/{number}/assignees | Assign reviewers | owner, repo, number, assignees[]* | — |
| DELETE | /repos/{owner}/{repo}/pulls/{number}/assignees | Remove reviewers | owner, repo, number, assignees[]* | — |
| PATCH | /repos/{owner}/{repo}/pulls/{number}/assignees | Reset review status | owner, repo, number | reset_all |
| POST | /repos/{owner}/{repo}/pulls/{number}/testers | Assign testers | owner, repo, number, testers[]* | — |
| DELETE | /repos/{owner}/{repo}/pulls/{number}/testers | Remove testers | owner, repo, number, testers[]* | — |
| PATCH | /repos/{owner}/{repo}/pulls/{number}/testers | Reset test status | owner, repo, number | reset_all |
| POST | /repos/{owner}/{repo}/pulls/{number}/test | Handle test | owner, repo, number | force |
| POST | /repos/{owner}/{repo}/pulls/{number}/review | Handle review | owner, repo, number | force |
| GET | /repos/{owner}/{repo}/pulls/{number}/labels | List PR labels | owner, repo, number | — |
| POST | /repos/{owner}/{repo}/pulls/{number}/labels | Add labels to PR | owner, repo, number, labels[]* | — |
| PUT | /repos/{owner}/{repo}/pulls/{number}/labels | Replace all PR labels | owner, repo, number, labels[]* | — |
| DELETE | /repos/{owner}/{repo}/pulls/{number}/labels/{name} | Remove label from PR | owner, repo, number, name | — |
| GET | /repos/{owner}/{repo}/pulls/{number}/issues | Associated issues | owner, repo, number | — |
| GET | /repos/{owner}/{repo}/pulls/{number}/operate_logs | Operation logs | owner, repo, number | sort, page, per_page |
| GET | /enterprises/{enterprise}/pull_requests | Enterprise PR list | enterprise | state, page |
| GET | /org/{org}/pull_requests | Org PR list | org | state, page |
| GET | /users/merge_requests | Authorized user's PR list | — | state, page, per_page |

---

## Repositories

| Method | Endpoint | Description | Required Params | Optional Params |
|--------|----------|-------------|-----------------|-----------------|
| GET | /repos/{owner}/{repo} | Get repo info | owner, repo | — |
| PATCH | /repos/{owner}/{repo} | Update repo settings | owner, repo | name, description, private, has_issues, has_wiki |
| DELETE | /repos/{owner}/{repo} | Delete repo | owner, repo | — |
| GET | /users/{username}/repos | List user repos | username | page, per_page |
| GET | /user/repos | List authorized user repos | — | page, per_page |
| POST | /user/repos | Create personal repo | name* | private, description, auto_init |
| POST | /orgs/{org}/repos | Create org repo | org, name* | private, description |
| POST | /repos/{owner}/{repo}/forks | Fork repo | owner, repo | organization |
| GET | /repos/{owner}/{repo}/forks | List forks | owner, repo | page, per_page |
| GET | /repos/{owner}/{repo}/contents/{path} | Get file contents | owner, repo, path | ref |
| POST | /repos/{owner}/{repo}/contents/{path} | Create file | owner, repo, path, content*, message* | branch |
| PUT | /repos/{owner}/{repo}/contents/{path} | Update file | owner, repo, path, content*, sha*, message* | branch |
| DELETE | /repos/{owner}/{repo}/contents/{path} | Delete file | owner, repo, path, sha*, message* | branch |
| GET | /repos/{owner}/{repo}/raw/{path} | Raw file content | owner, repo, path | ref |
| GET | /repos/{owner}/{repo}/git/trees/{sha} | Get tree | owner, repo, sha | recursive |
| GET | /repos/{owner}/{repo}/git/blobs/{sha} | Get blob | owner, repo, sha | — |
| GET | /repos/{owner}/{repo}/languages | Language stats | owner, repo | — |
| GET | /repos/{owner}/{repo}/contributors | Contributors | owner, repo | page, per_page |
| GET | /repos/{owner}/{repo}/stargazers | Stargazers | owner, repo | page, per_page |
| GET | /repos/{owner}/{repo}/subscribers | Watchers | owner, repo | page, per_page |

---

## Branches

| Method | Endpoint | Description | Required Params | Optional Params |
|--------|----------|-------------|-----------------|-----------------|
| GET | /repos/{owner}/{repo}/branches | List branches | owner, repo | page, per_page |
| GET | /repos/{owner}/{repo}/branches/{branch} | Get branch | owner, repo, branch | — |
| POST | /repos/{owner}/{repo}/branches | Create branch | owner, repo, branch_name*, ref* | — |
| DELETE | /repos/{owner}/{repo}/branches/{branch} | Delete branch | owner, repo, branch | — |

---

## Commits

| Method | Endpoint | Description | Required Params | Optional Params |
|--------|----------|-------------|-----------------|-----------------|
| GET | /repos/{owner}/{repo}/commits | List commits | owner, repo | sha, page, per_page |
| GET | /repos/{owner}/{repo}/commits/{sha} | Get commit | owner, repo, sha | — |

---

## Issues

| Method | Endpoint | Description | Required Params | Optional Params |
|--------|----------|-------------|-----------------|-----------------|
| GET | /repos/{owner}/{repo}/issues | List issues | owner, repo | state, page, per_page |
| POST | /repos/{owner}/issues | Create issue | owner, title*, repo* | body, labels, assignees |
| GET | /repos/{owner}/{repo}/issues/{number} | Get issue | owner, repo, number | — |
| PATCH | /repos/{owner}/issues/{number} | Update issue | owner, number, repo* | title, state, body, labels, assignees |
| GET | /repos/{owner}/{repo}/issues/{number}/comments | List issue comments | owner, repo, number | page, per_page |
| POST | /repos/{owner}/{repo}/issues/{number}/comments | Add issue comment | owner, repo, number, body* | — |

---

## Tags

| Method | Endpoint | Description | Required Params | Optional Params |
|--------|----------|-------------|-----------------|-----------------|
| GET | /repos/{owner}/{repo}/tags | List tags | owner, repo | page, per_page |
| POST | /repos/{owner}/{repo}/tags | Create tag | owner, repo, tag_name* | message, target |
| DELETE | /repos/{owner}/{repo}/tags/{tag} | Delete tag | owner, repo, tag | — |

---

## Labels

| Method | Endpoint | Description | Required Params | Optional Params |
|--------|----------|-------------|-----------------|-----------------|
| GET | /repos/{owner}/{repo}/labels | List labels | owner, repo | — |
| POST | /repos/{owner}/{repo}/labels | Create label | owner, repo, name*, color* | — |
| PATCH | /repos/{owner}/{repo}/labels/{name} | Update label | owner, repo, name | new_name, color |
| DELETE | /repos/{owner}/{repo}/labels/{name} | Delete label | owner, repo, name | — |

---

## Users

| Method | Endpoint | Description | Required Params | Optional Params |
|--------|----------|-------------|-----------------|-----------------|
| GET | /user | Get authenticated user | — | — |
| GET | /users/{username} | Get user by username | username | — |
| GET | /users/{username}/starred | User starred repos | username | page, per_page |

---

## Organizations

| Method | Endpoint | Description | Required Params | Optional Params |
|--------|----------|-------------|-----------------|-----------------|
| GET | /user/orgs | List user's orgs | — | page, per_page |
| GET | /orgs/{org}/repos | List org repos | org | page, per_page |
| GET | /orgs/{org}/members | List org members | org | page, per_page |

---

## Search

| Method | Endpoint | Description | Required Params | Optional Params |
|--------|----------|-------------|-----------------|-----------------|
| GET | /search/repositories | Search repos | q* | page, per_page, sort, order |
| GET | /search/issues | Search issues | q* | page, per_page, sort, order |

---

## Webhooks

| Method | Endpoint | Description | Required Params | Optional Params |
|--------|----------|-------------|-----------------|-----------------|
| GET | /repos/{owner}/{repo}/hooks | List webhooks | owner, repo | — |
| POST | /repos/{owner}/{repo}/hooks | Create webhook | owner, repo, url* | content_type, events[], active |
| PATCH | /repos/{owner}/{repo}/hooks/{id} | Update webhook | owner, repo, id | url, content_type, events[], active |
| DELETE | /repos/{owner}/{repo}/hooks/{id} | Delete webhook | owner, repo, id | — |

---

## Notes

- **Rate limit**: 50 req/min, 4000 req/hour
- **Status codes**:
  - `200 OK` — Request succeeded
  - `201 Created` — Resource created
  - `204 No Content` — Success with no response body (DELETE)
  - `400 Bad Request` — Invalid parameters
  - `401 Unauthorized` — Missing or invalid token
  - `404 Not Found` — Resource does not exist
  - `429 Rate Limited` — Request quota exceeded
- **Params marked with `*`** are required
- **Pagination**: Use `page` (1-based) and `per_page` (default 20, max 100)

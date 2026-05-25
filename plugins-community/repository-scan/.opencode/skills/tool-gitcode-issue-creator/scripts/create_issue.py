#!/usr/bin/env python3
"""GitCode Issue 创建工具"""

import subprocess
import urllib.parse
import requests
import sys
import re

API_BASE = "https://api.gitcode.com/api/v5"

def extract_issue_body(content):
    """提取 Issue 正文内容，去除元数据和底部提交地址"""
    if not content:
        return content
    
    lines = content.strip().split('\n')
    
    start_idx = 0
    for i, line in enumerate(lines):
        if line.strip() == '---':
            start_idx = i + 1
            break
    
    end_idx = len(lines)
    for i in range(len(lines) - 1, -1, -1):
        if lines[i].strip() == '---':
            end_idx = i
            break
    
    body_lines = lines[start_idx:end_idx]
    
    while body_lines and body_lines[0].strip() == '':
        body_lines.pop(0)
    while body_lines and body_lines[-1].strip() == '':
        body_lines.pop()
    
    return '\n'.join(body_lines)

def get_token():
    """从 git credential store 获取 GitCode token"""
    result = subprocess.run(
        ["git", "credential", "fill"],
        input="protocol=https\nhost=gitcode.com\n\n",
        capture_output=True,
        text=True
    )
    lines = result.stdout.strip().split("\n")
    token = None
    for line in lines:
        if line.startswith("password="):
            token = line.split("=", 1)[1]
            break
    return token

def get_project_id(project_path, token):
    """获取项目 ID"""
    encoded_path = urllib.parse.quote(project_path, safe="")
    url = f"{API_BASE}/projects/{encoded_path}"
    resp = requests.get(url, headers={"PRIVATE-TOKEN": token})
    resp.raise_for_status()
    return resp.json()["id"]

def create_issue(project_id, title, description, token, labels=None):
    """创建 Issue"""
    url = f"{API_BASE}/projects/{project_id}/issues"
    data = {"title": title, "description": description}
    if labels:
        data["labels"] = labels
    resp = requests.post(url, headers={"PRIVATE-TOKEN": token}, data=data)
    resp.raise_for_status()
    return resp.json()

def parse_project_path(url_or_path):
    """从 URL 或路径提取项目路径"""
    if url_or_path.startswith("http"):
        path = url_or_path.split("gitcode.com/")[-1].rstrip("/")
        if path.endswith(".git"):
            path = path[:-4]
        return path
    return url_or_path

if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("用法: create_issue.py <项目URL/路径> <标题> [描述] [标签]")
        sys.exit(1)
    
    project_url = sys.argv[1]
    title = sys.argv[2]
    description_raw = sys.argv[3] if len(sys.argv) > 3 else ""
    labels = sys.argv[4] if len(sys.argv) > 4 else None
    
    description = extract_issue_body(description_raw)
    
    token = get_token()
    if not token:
        print("错误: 无法获取 GitCode token")
        sys.exit(1)
    
    project_path = parse_project_path(project_url)
    project_id = get_project_id(project_path, token)
    
    issue = create_issue(project_id, title, description, token, labels)
    
    web_url = issue.get("web_url", "")
    print(f"Issue #{issue['iid']} 已创建: {web_url}")
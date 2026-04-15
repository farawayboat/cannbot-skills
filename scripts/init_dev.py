#!/usr/bin/env python3
"""
CANN Agent 开发环境初始化脚本
功能：初始化 agent 开发环境，安装开发所需的技能、工具和配置
支持：opencode 和 claude 两种 agent 开发环境
"""

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path
from typing import Dict, List, Optional


COMPONENTS = {
    "skill-creator": {
        "name": "skill-creator",
        "description": "技能开发工具 - 创建、测试和优化 agent 技能的核心工具",
        "repo": "https://github.com/anthropics/skills/archive/refs/heads/main.zip",
        "source_path": "skills/skill-creator",
        "required": True,
    },
}


def print_step(message: str):
    """打印步骤信息"""
    print(f"\n{'='*60}")
    print(f"  {message}")
    print(f"{'='*60}\n")


def print_success(message: str):
    """打印成功信息"""
    print(f"✓ {message}")


def print_error(message: str):
    """打印错误信息"""
    print(f"✗ {message}", file=sys.stderr)


def print_info(message: str):
    """打印提示信息"""
    print(f"ℹ {message}")


def print_warning(message: str):
    """打印警告信息"""
    print(f"⚠ {message}", file=sys.stderr)


def download_component(component_id: str, temp_dir: Path) -> Path:
    """下载指定组件"""
    component = COMPONENTS[component_id]
    print_step(f"下载组件: {component['name']}")
    print_info(f"描述: {component['description']}")
    
    zip_path = temp_dir / f"{component_id}.zip"
    extract_path = temp_dir / "extracted"
    
    try:
        print_info(f"从 {component['repo']} 下载...")
        urllib.request.urlretrieve(component['repo'], zip_path)
        print_success("下载完成")
        
        print_info("解压文件...")
        with zipfile.ZipFile(zip_path, 'r') as zip_ref:
            zip_ref.extractall(extract_path)
        print_success("解压完成")
        
        if "github.com" in component['repo']:
            source_path = extract_path / "skills-main" / component['source_path']
        else:
            source_path = extract_path / component['source_path']
        
        if not source_path.exists():
            raise FileNotFoundError(f"未找到组件目录: {source_path}")
        
        return source_path
    except Exception as e:
        print_error(f"下载失败: {e}")
        raise


def install_component_for_opencode(component_path: Path, component_id: str, project_root: Path):
    """为 OpenCode 环境安装组件"""
    component = COMPONENTS[component_id]
    print_step(f"为 OpenCode 安装组件: {component['name']}")
    
    opencode_skills_dir = project_root / ".opencode" / "skills"
    opencode_skills_dir.mkdir(parents=True, exist_ok=True)
    
    target_path = opencode_skills_dir / component_id
    
    if target_path.exists():
        print_info(f"删除已存在的组件: {target_path}")
        shutil.rmtree(target_path)
    
    shutil.copytree(component_path, target_path)
    print_success(f"组件已安装到: {target_path}")
    
    skill_md = target_path / "SKILL.md"
    if skill_md.exists():
        print_info(f"组件文档: {skill_md}")
    
    return target_path


def install_component_for_claude(component_path: Path, component_id: str, project_root: Path):
    """为 Claude 环境安装组件"""
    component = COMPONENTS[component_id]
    print_step(f"为 Claude 安装组件: {component['name']}")
    
    claude_skills_dir = project_root / ".claude" / "skills"
    claude_skills_dir.mkdir(parents=True, exist_ok=True)
    
    target_path = claude_skills_dir / component_id
    
    if target_path.exists():
        print_info(f"删除已存在的组件: {target_path}")
        shutil.rmtree(target_path)
    
    shutil.copytree(component_path, target_path)
    print_success(f"组件已安装到: {target_path}")
    
    skill_md = target_path / "SKILL.md"
    if skill_md.exists():
        print_info(f"组件文档: {skill_md}")
    
    return target_path


def verify_component(component_path: Path, component_id: str):
    """验证组件安装"""
    component = COMPONENTS[component_id]
    print_step(f"验证组件: {component['name']}")
    
    required_files = ["SKILL.md"]
    required_dirs = ["scripts", "references"]
    
    all_ok = True
    
    for file_name in required_files:
        file_path = component_path / file_name
        if file_path.exists():
            print_success(f"找到文件: {file_name}")
        else:
            print_error(f"缺少文件: {file_name}")
            all_ok = False
    
    for dir_name in required_dirs:
        dir_path = component_path / dir_name
        if dir_path.exists() and dir_path.is_dir():
            print_success(f"找到目录: {dir_name}")
        else:
            print_error(f"缺少目录: {dir_name}")
            all_ok = False
    
    return all_ok


def create_project_config(env_type: str, project_root: Path):
    """创建开发环境配置文件"""
    print_step("创建开发环境配置")
    
    if env_type == "opencode":
        config_file = project_root / ".opencode" / "config.json"
        config_data = {
            "skills_dir": ".opencode/skills",
            "agents_dir": "ops/agents",
            "teams_dir": "ops/teams",
            "examples_dir": "examples"
        }
    else:
        config_file = project_root / ".claude" / "config.json"
        config_data = {
            "skills_dir": ".claude/skills",
            "agents_dir": "ops/agents",
            "teams_dir": "ops/teams",
            "examples_dir": "examples"
        }
    
    config_file.parent.mkdir(parents=True, exist_ok=True)
    
    if config_file.exists():
        print_info(f"配置文件已存在: {config_file}")
        with open(config_file, 'r', encoding='utf-8') as f:
            existing_config = json.load(f)
        existing_config.update(config_data)
        config_data = existing_config
    
    with open(config_file, 'w', encoding='utf-8') as f:
        json.dump(config_data, f, indent=2, ensure_ascii=False)
    
    print_success(f"配置文件已更新: {config_file}")
    return config_file


def list_available_components():
    """列出所有可用组件"""
    print("\n可用组件列表:")
    print("-" * 60)
    for comp_id, comp_info in COMPONENTS.items():
        required = " [必需]" if comp_info.get('required') else ""
        print(f"  {comp_id}:{required}")
        print(f"    {comp_info['description']}")
    print("-" * 60)


def main():
    parser = argparse.ArgumentParser(
        description="CANN Agent 开发环境初始化工具",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  # 列出所有可用组件
  python init_dev.py --list
  
  # 为 OpenCode 安装所有组件（默认）
  python init_dev.py --type opencode
  
  # 为 Claude 安装所有组件
  python init_dev.py --type claude
  
  # 同时为两种环境安装
  python init_dev.py --type both
  
  # 安装指定组件
  python init_dev.py --components skill-creator
  
  # 安装多个组件
  python init_dev.py --components skill-creator,another-component
        """
    )
    
    parser.add_argument(
        '--type', '-t',
        choices=['opencode', 'claude', 'both'],
        default='opencode',
        help='Agent 开发环境类型 (默认: opencode)'
    )
    
    parser.add_argument(
        '--components', '-c',
        type=str,
        default=None,
        help='要安装的组件列表，用逗号分隔 (默认: 安装所有必需组件)'
    )
    
    parser.add_argument(
        '--list', '-l',
        action='store_true',
        help='列出所有可用组件'
    )
    
    parser.add_argument(
        '--project-root', '-p',
        type=Path,
        default=None,
        help='项目根目录 (默认: 脚本所在目录的上一级)'
    )
    
    parser.add_argument(
        '--skip-config',
        action='store_true',
        help='跳过创建配置文件'
    )
    
    parser.add_argument(
        '--force', '-f',
        action='store_true',
        help='强制覆盖已存在的文件'
    )
    
    args = parser.parse_args()
    
    if args.list:
        list_available_components()
        return
    
    if args.project_root is None:
        script_dir = Path(__file__).parent
        args.project_root = script_dir.parent
    
    print(f"\n🚀 CANN Agent 开发环境初始化工具")
    print(f"{'='*60}")
    print(f"开发环境类型: {args.type}")
    print(f"项目根目录: {args.project_root}")
    
    if not args.project_root.exists():
        print_error(f"项目根目录不存在: {args.project_root}")
        sys.exit(1)
    
    if args.components:
        components_to_install = [c.strip() for c in args.components.split(',')]
        for comp in components_to_install:
            if comp not in COMPONENTS:
                print_error(f"未知组件: {comp}")
                print_info("使用 --list 查看所有可用组件")
                sys.exit(1)
    else:
        components_to_install = [k for k, v in COMPONENTS.items() if v.get('required', False)]
    
    if not components_to_install:
        print_warning("没有指定要安装的组件")
        return
    
    print(f"将安装的组件: {', '.join(components_to_install)}")
    
    with tempfile.TemporaryDirectory() as temp_dir:
        temp_path = Path(temp_dir)
        
        try:
            for component_id in components_to_install:
                component_source = download_component(component_id, temp_path)
                
                if args.type in ['opencode', 'both']:
                    opencode_path = install_component_for_opencode(
                        component_source, component_id, args.project_root
                    )
                    if not verify_component(opencode_path, component_id):
                        print_error(f"OpenCode 环境组件 {component_id} 验证失败")
                        sys.exit(1)
                
                if args.type in ['claude', 'both']:
                    claude_path = install_component_for_claude(
                        component_source, component_id, args.project_root
                    )
                    if not verify_component(claude_path, component_id):
                        print_error(f"Claude 环境组件 {component_id} 验证失败")
                        sys.exit(1)
            
            if not args.skip_config:
                if args.type in ['opencode', 'both']:
                    create_project_config('opencode', args.project_root)
                if args.type in ['claude', 'both']:
                    create_project_config('claude', args.project_root)
            
            print_step("开发环境初始化完成")
            print_success("✨ Agent 开发环境已成功初始化！")
            print_info(f"已安装 {len(components_to_install)} 个开发工具")
            
            print("\n" + "="*60)
            print("  开发环境已就绪")
            print("="*60)
            
            print("\n📂 环境结构:")
            if args.type in ['opencode', 'both']:
                print("  OpenCode 开发环境:")
                print("    ├── .opencode/")
                print("    │   ├── skills/         # Agent 技能库")
                print("    │   └── config.json     # 环境配置")
                print("    ├── ops/")
                print("    │   ├── agents/         # Agent 定义")
                print("    │   ├── skills/         # 技能模块")
                print("    │   └── teams/          # Agent Teams 配置")
                print("    使用: opencode 命令自动加载开发环境")

            if args.type in ['claude', 'both']:
                print("  Claude 开发环境:")
                print("    ├── .claude/")
                print("    │   ├── skills/         # Agent 技能库")
                print("    │   └── config.json     # 环境配置")
                print("    ├── ops/")
                print("    │   ├── agents/         # Agent 定义")
                print("    │   ├── skills/         # 技能模块")
                print("    │   └── teams/          # Agent Teams 配置")
                print("    使用: claude 命令自动加载开发环境")

            print("\n🚀 开始 Agent 开发:")
            print("  1. 查看开发工具: ls .opencode/skills/")
            print("  2. 阅读工具文档: cat .opencode/skills/*/SKILL.md")
            print("  3. 创建新技能: 在 opencode 中使用 skill-creator")
            print("  4. 查看 Agent 定义: ls ops/agents/")
            print("  5. 查看技能模块: ls ops/skills/")
            print("  6. 开发规范: docs/STANDARDS.md")
            
        except Exception as e:
            print_error(f"初始化失败: {e}")
            import traceback
            traceback.print_exc()
            sys.exit(1)


if __name__ == "__main__":
    main()

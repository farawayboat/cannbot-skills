#!/usr/bin/env python3
"""torch_npu API 本地文档查询工具。

数据源：torch_npu 安装包内的 _op_plugin_docs.py（build 时由 op-plugin
仓的 codegen 模板拷入，含已生成 docstring 的算子条目，数量随版本浮动）。

跟用户实际安装的 torch_npu 版本严格绑定，零网络依赖，零版本 drift。

注意：op-plugin codegen 覆盖率有限，部分算子在 torch_npu 里可调用但
_op_plugin_docs.py 没有对应条目，此时 show 会明确提示算子存在但无 docstring。

子命令：
  show   单 API 详情
  search 反向搜索（按关键词匹配 API 名或文档内容）
  list   枚举所有算子名

示例：
  python3 torch_npu_doc.py show  npu_fusion_attention
  python3 torch_npu_doc.py search attention
  python3 torch_npu_doc.py search "MoE" --max 20
  python3 torch_npu_doc.py list
  python3 torch_npu_doc.py list --prefix npu_

无 torch_npu 环境时可显式指定文档路径：
  python3 torch_npu_doc.py --docs-path /path/to/_op_plugin_docs.py list
"""

from __future__ import annotations

import argparse
import os
import re
import sys


DOC_ENTRY_PATTERN = re.compile(
    r'_add_torch_npu_docstr\(\s*"([^"]+)"\s*,\s*"""(.+?)"""',
    re.DOTALL,
)


def resolve_docs_path(explicit_path: str | None) -> str:
    """定位 _op_plugin_docs.py 的位置。"""
    if explicit_path:
        if not os.path.isfile(explicit_path):
            sys.exit(f"指定的 --docs-path 不存在: {explicit_path}")
        return explicit_path

    try:
        import torch_npu
    except ImportError:
        sys.exit(
            "torch_npu 未安装。请在装有 torch_npu 的 NPU 环境中运行，"
            "或用 --docs-path 显式指定 _op_plugin_docs.py 路径。"
        )

    candidate = os.path.join(torch_npu.__path__[0], "_op_plugin_docs.py")
    if not os.path.isfile(candidate):
        sys.exit(
            f"未在 torch_npu 包内找到 _op_plugin_docs.py: {candidate}\n"
            "可能 torch_npu 版本过旧或非官方 build，请用 --docs-path 指定文档源。"
        )
    return candidate


def parse_doc_entries(docs_path: str) -> list[tuple[str, str]]:
    """解析 _op_plugin_docs.py，返回 [(api_name, docstring), ...]"""
    with open(docs_path, encoding="utf-8") as f:
        content = f.read()
    return DOC_ENTRY_PATTERN.findall(content)


def cmd_show(api_name: str, docs_path: str) -> None:
    """单 API 详情：优先运行时 __doc__，回退到文件解析。

    若算子存在但无 docstring（op-plugin codegen 未覆盖），给出明确提示
    而不是误导性的"未找到"。
    """
    api_exists_at_runtime = False
    try:
        import torch_npu

        if hasattr(torch_npu, api_name):
            api_exists_at_runtime = True
            obj = getattr(torch_npu, api_name)
            if obj is not None and obj.__doc__:
                print(obj.__doc__)
                return
    except ImportError:
        pass

    entries = parse_doc_entries(docs_path)
    for name, doc in entries:
        if name == api_name:
            print(doc.strip())
            return

    if api_exists_at_runtime:
        sys.exit(
            f"算子 {api_name} 在当前 torch_npu 环境中可调用，"
            f"但 op-plugin codegen 未生成对应 docstring 条目。\n"
            f"请查在线文档：\n"
            f"  https://gitcode.com/Ascend/op-plugin/blob/master/docs/context/"
            f"torch_npu-{api_name}.md\n"
            f"  https://www.hiascend.com/document/detail/zh/Pytorch（搜索：{api_name}）"
        )

    sys.exit(f"未找到 API: {api_name}")


def cmd_search(keyword: str, max_results: int, docs_path: str) -> None:
    """反向搜索：关键词匹配 API 名或文档内容。"""
    entries = parse_doc_entries(docs_path)
    keyword_lower = keyword.lower()

    results = []
    for name, doc in entries:
        if keyword_lower in name.lower() or keyword_lower in doc.lower():
            first_line = next(
                (line.strip() for line in doc.splitlines() if line.strip()), ""
            )
            if len(first_line) > 150:
                first_line = first_line[:147] + "..."
            results.append((name, first_line))
            if len(results) >= max_results:
                break

    if not results:
        sys.exit(f"未找到匹配 '{keyword}' 的算子。")

    print(f"搜索 '{keyword}' 找到 {len(results)} 个结果（上限 {max_results}）:\n")
    for i, (name, summary) in enumerate(results, 1):
        print(f"{i}. {name}")
        if summary:
            print(f"   {summary}")
        print()


def cmd_list(prefix: str | None, docs_path: str) -> None:
    """枚举所有算子名。"""
    entries = parse_doc_entries(docs_path)
    names = sorted({name for name, _ in entries})

    if prefix:
        names = [n for n in names if n.startswith(prefix)]

    for name in names:
        print(name)
    sys.stdout.flush()
    print(f"\n总计 {len(names)} 个算子。", file=sys.stderr)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="torch_npu API 本地文档查询",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__.split("子命令：", 1)[-1] if __doc__ else "",
    )
    parser.add_argument(
        "--docs-path",
        default=None,
        help="显式指定 _op_plugin_docs.py 路径（无 torch_npu 环境时使用）",
    )

    sub = parser.add_subparsers(dest="cmd", required=True)

    p_show = sub.add_parser("show", help="单 API 详情")
    p_show.add_argument("api_name", help="算子名，如 npu_fusion_attention")

    p_search = sub.add_parser("search", help="反向搜索")
    p_search.add_argument("keyword", help="关键词，匹配名字或文档内容")
    p_search.add_argument(
        "--max", type=int, default=10, dest="max_results", help="最多返回结果数（默认 10）"
    )

    p_list = sub.add_parser("list", help="枚举所有算子名")
    p_list.add_argument("--prefix", default=None, help="只列以该前缀开头的算子")

    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    docs_path = resolve_docs_path(args.docs_path)

    if args.cmd == "show":
        cmd_show(args.api_name, docs_path)
    elif args.cmd == "search":
        cmd_search(args.keyword, args.max_results, docs_path)
    elif args.cmd == "list":
        cmd_list(args.prefix, docs_path)


if __name__ == "__main__":
    main()

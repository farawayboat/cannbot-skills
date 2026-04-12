#!/usr/bin/env python3
"""
归档 progress.md 的工作区内容到 progress_history.md。

用法：
    python3 scripts/archive_progress.py cann-recipes-infer/models/{model}/progress.md

行为：
    1. 读取 progress.md
    2. 按标记分割为常驻区和工作区
    3. 工作区内容追加到同目录的 progress_history.md（带时间戳）
    4. progress.md 只保留常驻区

标记约定：
    常驻区和工作区用以下标记分隔：
    <!-- ===== 以上为常驻区，不清除 ===== -->
    <!-- ===== 以下为工作区，阶段推进时归档并清空 ===== -->
"""

import sys
import os
from datetime import datetime

SEPARATOR_END = "<!-- ===== 以上为常驻区，不清除 ===== -->"
SEPARATOR_START = "<!-- ===== 以下为工作区，阶段推进时归档并清空 ===== -->"


def archive_progress(progress_path: str) -> None:
    if not os.path.exists(progress_path):
        print(f"文件不存在: {progress_path}")
        sys.exit(1)

    with open(progress_path, "r", encoding="utf-8") as f:
        content = f.read()

    # 查找分隔标记
    if SEPARATOR_END not in content:
        print(f"未找到常驻区结束标记，跳过归档。")
        print(f"请确保 progress.md 包含标记：{SEPARATOR_END}")
        sys.exit(1)

    # 分割常驻区和工作区
    parts = content.split(SEPARATOR_END, 1)
    persistent_section = parts[0] + SEPARATOR_END

    if len(parts) > 1:
        work_section = parts[1]
        # 去掉工作区开始标记
        if SEPARATOR_START in work_section:
            work_section = work_section.split(SEPARATOR_START, 1)[1]
    else:
        work_section = ""

    work_section = work_section.strip()

    if not work_section:
        print("工作区为空，无需归档。")
        return

    # 归档到 progress_history.md
    progress_dir = os.path.dirname(os.path.abspath(progress_path))
    history_path = os.path.join(progress_dir, "progress_history.md")
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    archive_entry = f"\n\n---\n## 归档于 {timestamp}\n\n{work_section}\n"

    # 首次创建时：文件头 + 常驻区快照（Phase 0 信息供后续 Grep 查找）
    if not os.path.exists(history_path):
        header = "<!-- 本文件默认禁止全文加载（Read）。需要历史信息时请用 Grep 按关键字查找；仅阶段 5 优化总结允许一次性全文读取。 -->\n# 进度历史归档\n"
        # 去掉分隔标记，只保留常驻区正文
        persistent_text = parts[0].strip()
        header += f"\n## 常驻区快照（Phase 0）\n\n{persistent_text}\n"
        with open(history_path, "w", encoding="utf-8") as f:
            f.write(header)

    with open(history_path, "a", encoding="utf-8") as f:
        f.write(archive_entry)

    # 清空工作区，保留常驻区 + 空工作区标记
    new_content = f"{persistent_section}\n\n{SEPARATOR_START}\n\n"

    with open(progress_path, "w", encoding="utf-8") as f:
        f.write(new_content)

    work_lines = len(work_section.splitlines())
    print(f"归档完成：{work_lines} 行工作区内容 → {history_path}")
    print(f"progress.md 已清空工作区，保留常驻区。")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print(f"用法: {sys.argv[0]} <progress.md 路径>")
        sys.exit(1)

    archive_progress(sys.argv[1])

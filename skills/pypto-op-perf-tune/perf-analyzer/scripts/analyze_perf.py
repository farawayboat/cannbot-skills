#!/usr/bin/env python3
# coding: utf-8
# ----------------------------------------------------------------------------------------------------------
# Copyright (c) 2025-2026 Huawei Technologies Co., Ltd.
# This program is free software, you can redistribute it and/or modify it under the terms and conditions of
# CANN Open Software License Agreement Version 2.0 (the "License").
# Please refer to the License for details. You may not use this file except in compliance with the License.
# THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
# INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
# See LICENSE in the root of the software repository for the full text of the License.
# ----------------------------------------------------------------------------------------------------------
"""
PyPTO 性能分析脚本
从bubble_analysis.log中提取性能数据并计算性能指标
"""

import logging
import os
import re
import sys
from dataclasses import dataclass
from typing import Dict, List, Tuple


@dataclass
class CoreMetrics:
    """核心性能指标"""
    core_name: str
    task_num: int
    total_work_time: float
    total_wait_time: float
    wait_schedule_time: float
    wait_predecessor_time: float

    @property
    def aicore_time(self) -> float:
        """核心实际工作时间"""
        return self.total_work_time - self.total_wait_time

    @property
    def core_utilization(self) -> float:
        """核心利用率"""
        total_time = self.aicore_time + self.total_wait_time
        if total_time == 0:
            return 0.0
        return (self.aicore_time / total_time) * 100

    @property
    def bubble_rate(self) -> float:
        """气泡率"""
        total_time = self.aicore_time + self.wait_schedule_time
        if total_time == 0:
            return 0.0
        return (self.wait_schedule_time / total_time) * 100


def parse_bubble_analysis(log_path: str) -> List[CoreMetrics]:
    """解析bubble_analysis.log文件"""
    cores = []

    with open(log_path, 'r') as f:
        content = f.read()

    # 匹配核心信息
    core_pattern = (
        r'\[(AIC_\d+|AIV_\d+)\] Execute task num:(\d+)\s+Core Total Work Time: ([\d.]+)\s+'
        r'Total Wait Time: ([\d.]+)\s+Wait Schedule Time: ([\d.]+)\s+'
        r'Wait Predecessor Time: ([\d.]+)'
    )

    matches = re.findall(core_pattern, content)

    for match in matches:
        core_name = match[0]
        task_num = int(match[1])
        total_work_time = float(match[2])
        total_wait_time = float(match[3])
        wait_schedule_time = float(match[4])
        wait_predecessor_time = float(match[5])

        core = CoreMetrics(
            core_name=core_name,
            task_num=task_num,
            total_work_time=total_work_time,
            total_wait_time=total_wait_time,
            wait_schedule_time=wait_schedule_time,
            wait_predecessor_time=wait_predecessor_time
        )
        cores.append(core)

    return cores


def calculate_performance_metrics(cores: List[CoreMetrics]) -> Dict:
    """计算性能指标"""
    # 分离AIC和AIV核心
    aic_cores = [c for c in cores if c.core_name.startswith('AIC')]
    aiv_cores = [c for c in cores if c.core_name.startswith('AIV')]

    # 计算平均核心利用率
    avg_core_utilization = sum(c.core_utilization for c in cores) / len(cores) if cores else 0

    # 计算平均气泡率
    avg_bubble_rate = sum(c.bubble_rate for c in cores) / len(cores) if cores else 0

    # 计算AIC核心平均利用率
    avg_aic_utilization = sum(c.core_utilization for c in aic_cores) / len(aic_cores) if aic_cores else 0

    # 计算AIV核心平均利用率
    avg_aiv_utilization = sum(c.core_utilization for c in aiv_cores) / len(aiv_cores) if aiv_cores else 0

    # 计算AIC核心平均气泡率
    avg_aic_bubble_rate = sum(c.bubble_rate for c in aic_cores) / len(aic_cores) if aic_cores else 0

    # 计算AIV核心平均气泡率
    avg_aiv_bubble_rate = sum(c.bubble_rate for c in aiv_cores) / len(aiv_cores) if aiv_cores else 0

    # 算子实际执行时间（所有核心最大工作时间）
    max_work_time = max(c.total_work_time for c in cores) if cores else 0

    # 核心负载均衡度（标准差）
    if len(aic_cores) > 1:
        aic_times = [c.aicore_time for c in aic_cores]
        mean_time = sum(aic_times) / len(aic_times)
        variance = sum((t - mean_time) ** 2 for t in aic_times) / len(aic_times)
        std_dev = variance ** 0.5
        load_balance = (1 - std_dev / mean_time) * 100 if mean_time > 0 else 0
    else:
        load_balance = 100

    return {
        'avg_core_utilization': avg_core_utilization,
        'avg_bubble_rate': avg_bubble_rate,
        'avg_aic_utilization': avg_aic_utilization,
        'avg_aiv_utilization': avg_aiv_utilization,
        'avg_aic_bubble_rate': avg_aic_bubble_rate,
        'avg_aiv_bubble_rate': avg_aiv_bubble_rate,
        'max_work_time': max_work_time,
        'load_balance': load_balance,
        'aic_cores': aic_cores,
        'aiv_cores': aiv_cores,
        'all_cores': cores
    }


RATING_LABELS = [
    ('⭐⭐⭐⭐⭐', '优秀'),
    ('⭐⭐⭐⭐', '良好'),
    ('⭐⭐⭐', '一般'),
    ('⭐⭐', '较差'),
    ('⭐', '很差'),
]

RATING_THRESHOLDS = {
    'core_utilization': [90, 80, 60, 50],
    'load_balance': [90, 80, 60, 50],
    'bubble_rate': [2, 5, 10, 20],
}


def get_rating(value: float, metric_type: str) -> Tuple[str, str]:
    """获取性能评级"""
    thresholds = RATING_THRESHOLDS.get(metric_type)
    if thresholds is None:
        return '⭐', '未知'
    is_lower_better = metric_type == 'bubble_rate'
    for i, threshold in enumerate(thresholds):
        if (is_lower_better and value < threshold) or (not is_lower_better and value > threshold):
            return RATING_LABELS[i]
    return RATING_LABELS[-1]


@dataclass
class BottleneckRule:
    """瓶颈检测规则"""
    high_thresh: float
    mid_thresh: float
    high_label: str
    mid_label: str
    high_suggestion: str
    mid_suggestion: str
    is_lower_better: bool = False


def _check_threshold_bottleneck(value: float, rule: BottleneckRule) -> List[Dict]:
    """通用阈值瓶颈检测"""
    if rule.is_lower_better:
        is_high = value > rule.high_thresh
        is_mid = value > rule.mid_thresh
    else:
        is_high = value < rule.high_thresh
        is_mid = value < rule.mid_thresh

    if is_high:
        severity, impact = '高', '严重影响算子性能'
        label, suggestion = rule.high_label, rule.high_suggestion
    elif is_mid:
        severity, impact = '中', '影响算子性能'
        label, suggestion = rule.mid_label, rule.mid_suggestion
    else:
        return []

    return [{
        'type': label, 'severity': severity,
        'description': f'{label}：当前值为 {value:.2f}%',
        'impact': impact, 'suggestion': suggestion,
    }]


def analyze_bottlenecks(metrics: Dict) -> List[Dict]:
    """分析性能瓶颈"""
    bottlenecks = []
    bottlenecks.extend(_check_threshold_bottleneck(
        metrics['avg_core_utilization'],
        BottleneckRule(
            high_thresh=50, mid_thresh=70,
            high_label='核心利用率低', mid_label='核心利用率偏低',
            high_suggestion='建议调整Tilesize增大算术强度，或使用L2亲和调度',
            mid_suggestion='建议检查任务调度策略，优化内存访问')))
    bottlenecks.extend(_check_threshold_bottleneck(
        metrics['avg_bubble_rate'],
        BottleneckRule(
            high_thresh=20, mid_thresh=10,
            high_label='气泡率过高', mid_label='气泡率偏高',
            high_suggestion='建议增大任务粒度，使用loop_unroll优化',
            mid_suggestion='建议优化调度策略，使用L1Reuse优化',
            is_lower_better=True)))
    bottlenecks.extend(_check_threshold_bottleneck(
        metrics['load_balance'],
        BottleneckRule(
            high_thresh=60, mid_thresh=80,
            high_label='核心负载不均衡', mid_label='核心负载略有不均',
            high_suggestion='建议调整任务分配策略，优化tile size',
            mid_suggestion='建议检查任务分配是否均匀')))

    aic_cores = metrics['aic_cores']
    if aic_cores:
        max_wait_pred = max(c.wait_predecessor_time for c in aic_cores)
        if max_wait_pred > 500:
            bottlenecks.append({
                'type': '等待前驱时间过长', 'severity': '中',
                'description': f'最大等待前驱时间为 {max_wait_pred:.2f} us，任务依赖较多',
                'impact': '影响算子性能',
                'suggestion': '建议减少任务依赖，使用sg_set_scope合并子图',
            })
    return bottlenecks


def generate_optimization_suggestions(metrics: Dict, bottlenecks: List[Dict]) -> Dict:
    """生成优化建议"""
    suggestions = {
        'high_priority': [],
        'medium_priority': [],
        'low_priority': []
    }

    # 根据瓶颈生成建议
    for bottleneck in bottlenecks:
        if bottleneck['severity'] == '高':
            suggestions['high_priority'].append(bottleneck)
        elif bottleneck['severity'] == '中':
            suggestions['medium_priority'].append(bottleneck)
        else:
            suggestions['low_priority'].append(bottleneck)

    # 添加具体优化代码示例
    if metrics['avg_core_utilization'] < 50:
        suggestions['high_priority'].append({
             'type': '使用L2亲和调度',
             'code': '@pypto.jit(runtime_options={"device_sched_mode": 1})',
             'description': '启用L2亲和调度，减少核心间通信开销'
        })
        suggestions['high_priority'].append({
            'type': '调整Cube Tilesize',
            'code': 'pypto.set_cube_tile_shapes([128, 128], [128, 512], [128, 128])',
            'description': '增大Tilesize，提高算术强度'
        })

    if metrics['avg_bubble_rate'] > 10:
        suggestions['high_priority'].append({
            'type': '使用loop_unroll',
            'code': '''for b, k in pypto.loop_unroll(A.shape[0] // 64, unroll_list=[64, 16, 4], name="A", idx_name='b'):
    if k <= 16:
        pypto.set_vec_tile_shapes(16, 64)
    else:
        pypto.set_vec_tile_shapes(64, 64)
    tile_a = A[b * 64:(b + k) * 64, :]
    tile_a = tile_a + 2
    B[b * 64:, :] = tile_a''',
            'description': '对于循环类任务动态轴范围较广时开启loop_unroll'
        })
        suggestions['medium_priority'].append({
            'type': '使用L1Reuse优化',
            'code': 'pypto.set_pass_options(cube_l1_reuse_setting={0: 8})',
            'description': '启用L1缓存复用，减少内存访问'
        })

    if metrics['load_balance'] < 80:
        suggestions['medium_priority'].append({
            'type': '优化任务分配',
            'code': '# 调整tile size使任务更均匀\npypto.set_vec_tile_shapes(64, 64)',
            'description': '调整tile size使任务分配更均匀'
        })

    return suggestions


DESC_TO_SCORE = {'优秀': 5, '良好': 4, '一般': 3, '较差': 2, '很差': 1}
OVERALL_THRESHOLDS = [(4.5, '优秀'), (3.5, '良好'), (2.5, '一般'), (1.5, '较差')]


def _format_core_table(cores: List[CoreMetrics]) -> str:
    """格式化核心性能表格行"""
    lines = []
    for core in cores:
        lines.append(
            f"| {core.core_name} | {core.task_num} | {core.total_work_time:.2f} | "
            f"{core.total_wait_time:.2f} | {core.wait_schedule_time:.2f} | "
            f"{core.wait_predecessor_time:.2f} | {core.aicore_time:.2f} | "
            f"{core.core_utilization:.2f}% | {core.bubble_rate:.2f}% |"
        )
    return '\n'.join(lines)


def _format_suggestions_section(suggestions: Dict) -> str:
    """格式化优化建议章节"""
    parts = []
    for priority, title in [('high_priority', '高优先级优化'),
                            ('medium_priority', '中优先级优化'),
                            ('low_priority', '低优先级优化')]:
        items = suggestions[priority]
        if not items:
            continue
        parts.append(f"### {title}\n")
        for i, s in enumerate(items, 1):
            parts.append(f"{i}. **{s['type']}**")
            parts.append(f"   - 描述: {s.get('description', '')}")
            if 'code' in s:
                parts.append(f"   - 代码:\n```python\n{s['code']}\n```")
            parts.append("")
    return '\n'.join(parts)


def _build_rating_section(metrics: Dict) -> tuple:
    """计算性能评级信息"""
    util_rating, util_desc = get_rating(metrics['avg_core_utilization'], 'core_utilization')
    bubble_rating, bubble_desc = get_rating(metrics['avg_bubble_rate'], 'bubble_rate')
    balance_rating, balance_desc = get_rating(metrics['load_balance'], 'load_balance')

    scores = [DESC_TO_SCORE.get(d, 1) for d in (util_desc, bubble_desc, balance_desc)]
    avg_score = sum(scores) / len(scores)
    overall_rating, overall_desc = RATING_LABELS[-1]
    for threshold, desc in OVERALL_THRESHOLDS:
        if avg_score >= threshold:
            overall_rating, _ = get_rating(threshold * 20, 'core_utilization')
            overall_desc = desc
            break
    return (util_rating, util_desc, bubble_rating, bubble_desc,
            balance_rating, balance_desc, overall_rating, overall_desc)


def _build_bottleneck_text(bottlenecks: list) -> str:
    """生成瓶颈分析文本"""
    bottleneck_text = "未发现明显的性能瓶颈，性能表现良好。\n"
    if bottlenecks:
        lines = []
        for i, b in enumerate(bottlenecks, 1):
            lines.append(f"{i}. **{b['type']}** ({b['severity']})\n"
                         f"   - 描述: {b['description']}\n"
                         f"   - 影响: {b['impact']}\n"
                         f"   - 建议: {b['suggestion']}\n")
        bottleneck_text = '\n'.join(lines)
    return bottleneck_text


def generate_report(metrics: Dict, bottlenecks: List[Dict], suggestions: Dict, output_dir: str) -> str:
    """生成性能分析报告"""
    (util_rating, util_desc, bubble_rating, bubble_desc,
     balance_rating, balance_desc,
     overall_rating, overall_desc) = _build_rating_section(metrics)

    table_header = (
        "| 核心 | 任务数 | 总工作时间 | 总等待时间 | 等待调度时间 | 等待前驱时间 | AicoreTime | 核心利用率 | 气泡率 |\n"
        "|------|--------|------------|------------|--------------|--------------|------------|------------|--------|"
    )
    bottleneck_text = _build_bottleneck_text(bottlenecks)

    return f"""# PyPTO 算子性能分析报告

## 1. 核心性能指标

### 算子实际执行时间
**{metrics['max_work_time']:.2f} us**

### AIC 核心性能指标

{table_header}
{_format_core_table(metrics['aic_cores'])}

### AIV 核心性能指标

{table_header}
{_format_core_table(metrics['aiv_cores'])}

## 2. 性能指标统计

| 指标 | 数值 |
|------|------|
| 平均核心利用率 | {metrics['avg_core_utilization']:.2f}% |
| 平均气泡率 | {metrics['avg_bubble_rate']:.2f}% |
| AIC平均核心利用率 | {metrics['avg_aic_utilization']:.2f}% |
| AIV平均核心利用率 | {metrics['avg_aiv_utilization']:.2f}% |
| AIC平均气泡率 | {metrics['avg_aic_bubble_rate']:.2f}% |
| AIV平均气泡率 | {metrics['avg_aiv_bubble_rate']:.2f}% |
| 核心负载均衡度 | {metrics['load_balance']:.2f}% |

## 3. 性能评级

| 指标 | 当前值 | 目标值(⭐⭐⭐⭐⭐) | 评级 | 描述 |
|------|--------|----------------|------|------|
| 核心利用率 | {metrics['avg_core_utilization']:.2f}% | >90% | {util_rating} | {util_desc} |
| 气泡率 | {metrics['avg_bubble_rate']:.2f}% | <2% | {bubble_rating} | {bubble_desc} |
| 负载均衡度 | {metrics['load_balance']:.2f}% | >90% | {balance_rating} | {balance_desc} |

### 综合评级
**{overall_rating} ({overall_desc})**

## 4. 性能瓶颈分析

{bottleneck_text}
## 5. 性能优化建议

{_format_suggestions_section(suggestions)}

## 6. 性能数据文件位置

- 泳道图: {output_dir}/merged_swimlane.json
- 气泡分析: {output_dir}/bubble_analysis.log
- 性能追踪: {output_dir}/machine_runtime_operator_trace.json

可在 https://ui.perfetto.dev/ 上传泳道图文件进行可视化分析。
"""



def main():
    """主函数"""
    logging.basicConfig(level=logging.INFO, format='%(message)s')

    if len(sys.argv) < 2:
        logging.info("Usage: python analyze_perf.py <output_dir>")
        logging.info("Example: python analyze_perf.py models/glm_v4_5/output/output_20260304_171658_543682_529508")
        sys.exit(1)

    output_dir = sys.argv[1]
    bubble_log_path = os.path.join(output_dir, 'bubble_analysis.log')

    if not os.path.exists(bubble_log_path):
        logging.info(f"Error: bubble_analysis.log not found in {output_dir}")
        sys.exit(1)

    logging.info(f"正在分析性能数据: {bubble_log_path}")

    # 解析性能数据
    cores = parse_bubble_analysis(bubble_log_path)
    logging.info(f"找到 {len(cores)} 个核心")

    # 计算性能指标
    metrics = calculate_performance_metrics(cores)

    # 分析性能瓶颈
    bottlenecks = analyze_bottlenecks(metrics)

    # 生成优化建议
    suggestions = generate_optimization_suggestions(metrics, bottlenecks)

    # 生成报告
    report = generate_report(metrics, bottlenecks, suggestions, output_dir)

    # 保存报告
    report_path = os.path.join(output_dir, 'performance_analysis_report.md')
    with open(report_path, 'w') as f:
        f.write(report)

    logging.info(f"性能分析报告已生成: {report_path}")

    # 输出关键指标摘要
    logging.info("\n=== 性能指标摘要 ===")
    logging.info(f"平均核心利用率: {metrics['avg_core_utilization']:.2f}%")
    logging.info(f"平均气泡率: {metrics['avg_bubble_rate']:.2f}%")
    logging.info(f"核心负载均衡度: {metrics['load_balance']:.2f}%")
    logging.info(f"算子实际执行时间: {metrics['max_work_time']:.2f} us")
    logging.info(f"发现 {len(bottlenecks)} 个性能瓶颈")


if __name__ == '__main__':
    main()

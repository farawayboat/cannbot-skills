from src.core.base_analysis import BaseAnalysis
import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import PatternFill, Font, Alignment
import os

class {算子名}Analysis(BaseAnalysis):
    """{算子名}算子覆盖率分析"""
    
    def generate_report(self, cases_data, dimension_results, output_dir):
        """
        生成覆盖率分析报告
        
        Args:
            cases_data: 原始用例数据
            dimension_results: 各用例的维度分析结果列表
            output_dir: 输出目录
        """
        # 4.1 生成用例编码
        case_codes = self._generate_case_codes(dimension_results)
        
        # 4.2 识别冗余用例
        redundant_cases = self._identify_redundant_cases(case_codes)
        
        # 4.3 计算覆盖率
        coverage_stats = self._calculate_coverage(dimension_results)
        
        # 4.4 生成Excel报告
        self._generate_excel_report(
            cases_data, 
            dimension_results, 
            case_codes, 
            redundant_cases, 
            coverage_stats, 
            output_dir
        )
    
    def _generate_case_codes(self, dimension_results):
        """为每个用例生成唯一编码"""
        case_codes = []
        
        for case_result in dimension_results:
            # 拼接所有维度值作为编码
            code_parts = []
            for dim_name in sorted(case_result.keys()):
                code_parts.append(str(case_result[dim_name]))
            
            case_code = "_".join(code_parts)
            case_codes.append(case_code)
        
        return case_codes
    
    def _identify_redundant_cases(self, case_codes):
        """识别冗余用例（相同编码的用例）"""
        code_to_indices = {}
        redundant_indices = []
        
        for idx, code in enumerate(case_codes):
            if code in code_to_indices:
                code_to_indices[code].append(idx)
                redundant_indices.append(idx)
            else:
                code_to_indices[code] = [idx]
        
        return {
            "redundant_indices": redundant_indices,
            "unique_codes": len(code_to_indices),
            "total_cases": len(case_codes)
        }
    
    def _calculate_coverage(self, dimension_results):
        """计算各维度的覆盖率"""
        coverage_stats = {}
        
        if not dimension_results:
            return coverage_stats
        
        # 获取所有维度名称
        all_dimensions = list(dimension_results[0].keys())
        
        for dim in all_dimensions:
            # 收集该维度所有出现过的值
            actual_values = set()
            for case_result in dimension_results:
                if dim in case_result:
                    actual_values.add(case_result[dim])
            
            # 计算覆盖率（这里需要知道理论上的全量值）
            # 实际实现中，理论全量值应从dimensions_config中获取
            total_possible = 10  # 示例值，实际应从配置文件获取
            coverage = len(actual_values) / total_possible * 100 if total_possible > 0 else 0
            
            coverage_stats[dim] = {
                "actual_values": list(actual_values),
                "coverage_rate": f"{coverage:.2f}%",
                "missing_values": []  # 这里需要计算缺失值
            }
        
        return coverage_stats
    
    def _generate_excel_report(self, cases_data, dimension_results, case_codes, 
                               redundant_info, coverage_stats, output_dir):
        """生成三页Excel报告"""
        report_path = os.path.join(output_dir, f"{self.operator_name}_coverage_report.xlsx")
        
        with pd.ExcelWriter(report_path, engine='openpyxl') as writer:
            # Sheet1: 总覆盖率
            summary_data = {
                "指标": ["用例总数", "唯一编码数", "冗余用例数", "冗余率"],
                "数值": [
                    redundant_info["total_cases"],
                    redundant_info["unique_codes"],
                    len(redundant_info["redundant_indices"]),
                    f"{len(redundant_info['redundant_indices'])/redundant_info['total_cases']*100:.2f}%"
                ]
            }
            summary_df = pd.DataFrame(summary_data)
            summary_df.to_excel(writer, sheet_name='总覆盖率', index=False)
            
            # Sheet2: 各参数覆盖率
            coverage_data = []
            for dim, stats in coverage_stats.items():
                coverage_data.append({
                    "维度名称": dim,
                    "实际取值数": len(stats["actual_values"]),
                    "覆盖率": stats["coverage_rate"],
                    "实际取值": ", ".join(map(str, stats["actual_values"])),
                    "缺失取值": ", ".join(map(str, stats["missing_values"]))
                })
            coverage_df = pd.DataFrame(coverage_data)
            coverage_df.to_excel(writer, sheet_name='各参数覆盖率', index=False)
            
            # Sheet3: 用例评估
            case_eval_data = []
            for idx, (case_data, dim_result, code) in enumerate(zip(cases_data, dimension_results, case_codes)):
                # 判断是否保留（相同编码只保留第一条）
                if_reverse = "保留" if idx not in redundant_info["redundant_indices"] or idx == min(
                    [i for i, c in enumerate(case_codes) if c == code]
                ) else "删除"
                
                eval_row = {
                    "用例文件名": case_data.get("file_name", f"case_{idx}"),
                    "用例编码": code,
                    "是否保留": if_reverse
                }
                
                # 添加各维度值
                for dim_name, dim_value in dim_result.items():
                    eval_row[dim_name] = dim_value
                
                case_eval_data.append(eval_row)
            
            # 按编码排序，相同编码的用例放在一起
            case_eval_df = pd.DataFrame(case_eval_data)
            case_eval_df = case_eval_df.sort_values(by=["用例编码", "是否保留"], ascending=[True, False])
            case_eval_df.to_excel(writer, sheet_name='用例评估', index=False)
        
        print(f"✅ 覆盖率报告已生成: {report_path}")
        print(f"   1. 总覆盖率: 整体统计信息")
        print(f"   2. 各参数覆盖率: 各维度覆盖详情")
        print(f"   3. 用例评估: 每个用例的分析结果，相同编码用例已分组")
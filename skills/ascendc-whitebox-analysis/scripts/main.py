def analyze_operator(operator_name, case_dir, output_dir):
    """执行白盒化分析主流程"""
    
    # 1. 创建解析器
    parser = create_parser(operator_name)
    cases_data = parser.load_cases(case_dir)
    
    # 2. 创建算子分析器
    operator = create_operator(operator_name)
    
    # 3. 分析每个用例
    dimension_results = []
    for case_data in cases_data:
        dim_values = operator.analyze_case_dimensions(case_data)
        dimension_results.append(dim_values)
    
    # 4. 生成报告
    analyzer = create_analyzer(operator_name)
    analyzer.generate_report(cases_data, dimension_results, output_dir)
    
    # 5. 输出总结
    print("\n" + "="*50)
    print(f"白盒化分析完成 - {operator_name}")
    print("="*50)
    print(f"分析用例数: {len(cases_data)}")
    print(f"输出报告: {output_dir}")
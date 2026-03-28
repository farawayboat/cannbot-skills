def analyze_case_dimensions(self, case_config):
    """分析单个用例在各维度上的取值"""
    dimension_values = {}
    
    for dimension in self.dimensions_config:
        dim_name = dimension["name"]
        dim_desc = dimension["description"]
        
        # 3.1 处理shape/dtype类型维度
        if "shape" in dim_name or "dtype" in dim_name:
            dimension_values[dim_name] = self._extract_shape_dtype_value(case_config, dim_name, dim_desc)
        
        # 3.2 处理特性开关维度
        elif "开关" in dim_desc or "enable" in dim_name or "use_" in dim_name:
            dimension_values[dim_name] = self._extract_feature_switch(case_config, dim_name, dim_desc)
        
        # 3.3 处理切分pattern维度
        elif "切分" in dim_name:
            dimension_values[dim_name] = self._calculate_tiling_pattern(case_config, dim_name, dim_desc)
        
        # 其他自定义维度
        else:
            dimension_values[dim_name] = self._calculate_custom_dimension(case_config, dim_name, dim_desc)
    
    return dimension_values

def _calculate_tiling_pattern(self, case_config, dim_name, dim_desc):
    """计算切分pattern（核心分析逻辑）"""
    # 步骤1: 读取并理解算子原理
    self._read_operator_documentation()
    
    # 步骤2: 解析分核代码
    block_sizes = self._parse_kernel_splitting(case_config)
    
    # 步骤3: 解析tiling代码
    tiling_info = self._parse_tiling_logic(case_config)
    
    # 步骤4: 计算各阶段的切分情况
    pattern_result = self._compute_tiling_pattern(block_sizes, tiling_info, case_config)
    
    return pattern_result

def _parse_kernel_splitting(self, case_config):
    """解析分核代码逻辑"""
    # 定位分核代码文件
    kernel_files = [
        os.path.join(self.operator_dir, "kernel_launch.cpp"),
        os.path.join(self.operator_dir, "split_kernel.cu"),
        os.path.join(self.operator_dir, "kernel", "*.cpp"),
        os.path.join(self.operator_dir, "kernel", "*.cu")
    ]
    
    # 读取并解析分核逻辑
    # 这里需要根据实际算子代码实现具体解析逻辑
    # 示例：提取M、N、K轴的分核数
    block_sizes = {
        "M_blocks": 1,
        "N_blocks": 1,
        "K_blocks": 1
    }
    
    return block_sizes

def _parse_tiling_logic(self, case_config):
    """解析tiling计算逻辑"""
    # 定位tiling代码文件
    tiling_files = [
        os.path.join(self.operator_dir, "tiling.h"),
        os.path.join(self.operator_dir, "tiling.cpp"),
        os.path.join(self.operator_dir, "tiling", "*.h"),
        os.path.join(self.operator_dir, "tiling", "*.cpp")
    ]
    
    # 读取并解析tiling计算
    # 这里需要根据实际算子代码实现具体解析逻辑
    tiling_info = {
        "L1_block_M": 0,
        "L1_block_N": 0,
        "L1_block_K": 0,
        "L1_tail_M": 0,
        "L1_tail_N": 0,
        "L1_tail_K": 0,
        "L0_block_M": 0,
        "L0_block_N": 0,
        "L0_block_K": 0,
        "L0_tail_M": 0,
        "L0_tail_N": 0,
        "L0_tail_K": 0
    }
    
    return tiling_info

def _compute_tiling_pattern(self, block_sizes, tiling_info, case_config):
    """计算切分pattern（三进制编码）"""
    pattern = []
    
    # 分析L1阶段各轴切分
    pattern.append(self._get_axis_pattern(tiling_info["L1_block_M"], tiling_info["L1_tail_M"]))  # L1_M轴
    pattern.append(self._get_axis_pattern(tiling_info["L1_block_N"], tiling_info["L1_tail_N"]))  # L1_N轴
    pattern.append(self._get_axis_pattern(tiling_info["L1_block_K"], tiling_info["L1_tail_K"]))  # L1_K轴
    
    # 分析L0阶段各轴切分
    pattern.append(self._get_axis_pattern(tiling_info["L0_block_M"], tiling_info["L0_tail_M"]))  # L0_M轴
    pattern.append(self._get_axis_pattern(tiling_info["L0_block_N"], tiling_info["L0_tail_N"]))  # L0_N轴
    pattern.append(self._get_axis_pattern(tiling_info["L0_block_K"], tiling_info["L0_tail_K"]))  # L0_K轴
    
    # 合并多核结果（取并集）
    # 这里需要考虑多核情况，pattern应为所有核的并集
    final_pattern = self._merge_multi_core_patterns(pattern, block_sizes)
    
    return "".join(str(p) for p in final_pattern)

def _get_axis_pattern(self, block_size, tail_size):
    """判断单个轴的切分情况"""
    if block_size > 0 and tail_size == 0:
        return 0  # 仅整块
    elif block_size == 0 and tail_size > 0:
        return 1  # 仅尾块
    elif block_size > 0 and tail_size > 0:
        return 2  # 两者都有
    else:
        return 0  # 默认值
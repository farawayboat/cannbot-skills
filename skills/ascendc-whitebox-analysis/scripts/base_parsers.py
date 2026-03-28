from src.core.base_parser import BaseParser
import json
import os
import glob
import yaml
import importlib.util
import sys
import traceback

class {算子名}Parser(BaseParser):
    """{算子名}算子测试用例解析器（支持多种格式的参数映射）"""
    
    def __init__(self, operator_dir=None, mapping_file=None, mapping_object=None):
        """
        初始化解析器，加载参数映射
        
        Args:
            operator_dir: 算子目录路径
            mapping_file: 参数映射文件路径（可选）
            mapping_object: 直接传入的映射对象（可选）
        """
        super().__init__()
        self.operator_dir = operator_dir
        self.param_mapping = self._load_param_mapping(mapping_file, mapping_object)
        
    def _load_param_mapping(self, mapping_file=None, mapping_object=None):
        """
        加载参数映射文件，支持多种格式
        
        Args:
            mapping_file: 显式指定的映射文件路径
            mapping_object: 直接传入的映射对象（字典或函数）
            
        Returns:
            参数映射字典，如果找不到则返回空字典
        """
        # 1. 优先使用直接传入的映射对象
        if mapping_object is not None:
            return self._parse_mapping_object(mapping_object)
        
        # 2. 尝试从映射文件加载
        if mapping_file and os.path.exists(mapping_file):
            try:
                return self._parse_mapping_file(mapping_file)
            except Exception as e:
                print(f"⚠️  加载映射文件 {mapping_file} 失败: {e}")
                traceback.print_exc()
        
        # 3. 自动搜索映射文件
        mapping_candidates = self._get_mapping_file_candidates()
        
        # 尝试加载第一个存在的映射文件
        for file_path in mapping_candidates:
            if os.path.exists(file_path):
                try:
                    print(f"🔍 尝试加载映射文件: {file_path}")
                    mapping = self._parse_mapping_file(file_path)
                    print(f"✅ 成功加载映射文件: {file_path}")
                    return mapping
                except Exception as e:
                    print(f"⚠️  加载映射文件 {file_path} 失败: {e}")
                    continue
        
        # 4. 如果没有找到映射文件，输出提示信息
        print("⚠️  未找到参数映射文件，将使用原始参数名")
        print("   请在以下位置创建参数映射文件：")
        for candidate in mapping_candidates[:3]:  # 只显示前几个可能的位置
            print(f"     - {candidate}")
        print("   支持的格式：.py, .yaml, .yml, .json")
        
        return {"inputs": {}, "outputs": {}, "attrs": {}}
    
    def _get_mapping_file_candidates(self):
        """获取所有可能的映射文件路径"""
        candidates = []
        
        # 获取算子名
        if self.operator_dir:
            operator_name = os.path.basename(self.operator_dir)
        else:
            # 从类名提取算子名
            class_name = self.__class__.__name__
            if class_name.endswith("Parser"):
                operator_name = class_name[:-6]  # 去掉"Parser"
            else:
                operator_name = class_name
        
        # 1. 算子目录下的映射文件
        if self.operator_dir:
            candidates.extend([
                os.path.join(self.operator_dir, "config", f"param_mapping_{operator_name}.py"),
                os.path.join(self.operator_dir, "config", f"param_mapping_{operator_name}.yaml"),
                os.path.join(self.operator_dir, "config", f"param_mapping_{operator_name}.yml"),
                os.path.join(self.operator_dir, "config", f"param_mapping_{operator_name}.json"),
                os.path.join(self.operator_dir, "config", "param_mapping.py"),
                os.path.join(self.operator_dir, "config", "param_mapping.yaml"),
                os.path.join(self.operator_dir, "config", "param_mapping.yml"),
                os.path.join(self.operator_dir, "config", "param_mapping.json")
            ])
        
        # 2. 项目根目录的映射文件
        candidates.extend([
            f"./config/param_mapping_{operator_name}.py",
            f"./config/param_mapping_{operator_name}.yaml",
            f"./config/param_mapping_{operator_name}.yml",
            f"./config/param_mapping_{operator_name}.json",
            "./config/param_mapping.py",
            "./config/param_mapping.yaml",
            "./config/param_mapping.yml",
            "./config/param_mapping.json"
        ])
        
        return candidates
    
    def _parse_mapping_file(self, file_path):
        """
        解析映射文件，支持多种格式
        
        Args:
            file_path: 映射文件路径
            
        Returns:
            映射字典
        """
        file_ext = os.path.splitext(file_path)[1].lower()
        
        if file_ext == '.py':
            return self._parse_python_mapping(file_path)
        elif file_ext in ['.yaml', '.yml']:
            return self._parse_yaml_mapping(file_path)
        elif file_ext == '.json':
            return self._parse_json_mapping(file_path)
        else:
            # 尝试自动检测格式
            return self._auto_detect_mapping_format(file_path)
    
    def _parse_python_mapping(self, file_path):
        """解析Python脚本映射文件"""
        try:
            # 动态加载Python模块
            spec = importlib.util.spec_from_file_location("param_mapping_module", file_path)
            module = importlib.util.module_from_spec(spec)
            
            # 执行模块
            spec.loader.exec_module(module)
            
            # 方式1：模块中有PARAM_MAPPING变量
            if hasattr(module, "PARAM_MAPPING"):
                return module.PARAM_MAPPING
            
            # 方式2：模块中有get_mapping()函数
            elif hasattr(module, "get_mapping"):
                mapping_func = module.get_mapping
                if callable(mapping_func):
                    return mapping_func()
            
            # 方式3：模块中有ParamMapping类
            elif hasattr(module, "ParamMapping"):
                param_mapping_class = module.ParamMapping
                if hasattr(param_mapping_class, "get_mapping"):
                    # 创建实例并调用get_mapping
                    operator_name = os.path.basename(file_path).replace("param_mapping_", "").replace(".py", "")
                    instance = param_mapping_class(operator_name)
                    return instance.get_mapping()
            
            # 方式4：尝试查找其他可能命名的映射变量
            for attr_name in dir(module):
                if attr_name.lower().endswith("_mapping") and not attr_name.startswith("_"):
                    attr = getattr(module, attr_name)
                    if isinstance(attr, dict):
                        return attr
            
            raise ValueError(f"Python映射文件 {file_path} 中未找到有效的映射定义")
            
        except Exception as e:
            raise ValueError(f"解析Python映射文件失败: {e}")
    
    def _parse_yaml_mapping(self, file_path):
        """解析YAML映射文件"""
        with open(file_path, 'r', encoding='utf-8') as f:
            return yaml.safe_load(f)
    
    def _parse_json_mapping(self, file_path):
        """解析JSON映射文件"""
        with open(file_path, 'r', encoding='utf-8') as f:
            return json.load(f)
    
    def _auto_detect_mapping_format(self, file_path):
        """自动检测映射文件格式"""
        with open(file_path, 'r', encoding='utf-8') as f:
            content = f.read()
        
        # 尝试解析为JSON
        try:
            return json.loads(content)
        except json.JSONDecodeError:
            pass
        
        # 尝试解析为YAML
        try:
            return yaml.safe_load(content)
        except yaml.YAMLError:
            pass
        
        # 如果不是已知格式，尝试作为Python文件处理
        if file_path.endswith('.py') or 'PARAM_MAPPING' in content or 'def get_mapping' in content:
            return self._parse_python_mapping(file_path)
        
        raise ValueError(f"无法识别的映射文件格式: {file_path}")
    
    def _parse_mapping_object(self, mapping_object):
        """解析映射对象（字典或函数）"""
        if callable(mapping_object):
            # 如果是可调用对象（函数），调用它获取映射
            return mapping_object()
        elif isinstance(mapping_object, dict):
            # 如果是字典，直接使用
            return mapping_object
        else:
            raise ValueError(f"不支持的映射对象类型: {type(mapping_object)}")
    
    def load_cases(self, case_dir):
        """
        加载指定目录下的所有JSON用例文件
        返回用例配置列表，已应用参数映射
        """
        cases = []
        json_files = glob.glob(os.path.join(case_dir, "*.json"))
        
        for json_file in json_files:
            with open(json_file, 'r', encoding='utf-8') as f:
                case_data = json.load(f)
                
                # 提取关键配置信息，并应用参数映射
                parsed_case = {
                    "file_name": os.path.basename(json_file),
                    "inputs": self._parse_inputs(case_data),
                    "outputs": self._parse_outputs(case_data),
                    "attrs": self._parse_attrs(case_data),
                    "other_configs": self._parse_other_configs(case_data),
                    "original_inputs": case_data.get("inputs", []),  # 保留原始输入
                    "original_outputs": case_data.get("outputs", []),  # 保留原始输出
                }
                cases.append(parsed_case)
        
        return cases
    
    def _parse_inputs(self, case_data):
        """解析输入张量信息，应用参数映射"""
        inputs = []
        for idx, input_tensor in enumerate(case_data.get("inputs", [])):
            # 获取原始参数名
            original_name = input_tensor.get("name", f"input{idx}")
            
            # 应用参数映射
            mapped_name = self.param_mapping.get("inputs", {}).get(
                original_name, original_name
            )
            
            tensor_info = {
                "original_name": original_name,  # 保留原始名称
                "mapped_name": mapped_name,      # 映射后的名称
                "shape": input_tensor.get("shape", []),
                "dtype": input_tensor.get("dtype", ""),
                "format": input_tensor.get("format", ""),
                "value_range": input_tensor.get("value_range", []),
                "is_mapped": original_name != mapped_name  # 标记是否被映射
            }
            inputs.append(tensor_info)
        
        return inputs
    
    def _parse_attrs(self, case_data):
        """解析算子属性，应用参数映射"""
        attrs = {}
        for idx, attr in enumerate(case_data.get("attrs", [])):
            # 获取原始参数名
            original_name = attr.get("name", f"attr{idx}")
            
            # 应用参数映射
            mapped_name = self.param_mapping.get("attrs", {}).get(
                original_name, original_name
            )
            
            attrs[mapped_name] = {
                "original_name": original_name,  # 保留原始名称
                "mapped_name": mapped_name,      # 映射后的名称
                "value": attr.get("value"),
                "dtype": attr.get("dtype", ""),
                "is_mapped": original_name != mapped_name  # 标记是否被映射
            }
        
        return attrs
    
    def _parse_outputs(self, case_data):
        """解析输出张量信息，应用参数映射"""
        outputs = []
        for idx, output_tensor in enumerate(case_data.get("outputs", [])):
            # 获取原始参数名
            original_name = output_tensor.get("name", f"output{idx}")
            
            # 应用参数映射
            mapped_name = self.param_mapping.get("outputs", {}).get(
                original_name, original_name
            )
            
            tensor_info = {
                "original_name": original_name,  # 保留原始名称
                "mapped_name": mapped_name,      # 映射后的名称
                "shape": output_tensor.get("shape", []),
                "dtype": output_tensor.get("dtype", ""),
                "format": output_tensor.get("format", ""),
                "is_mapped": original_name != mapped_name  # 标记是否被映射
            }
            outputs.append(tensor_info)
        
        return outputs
    
    def _parse_other_configs(self, case_data):
        """解析其他配置信息"""
        other_configs = {}
        # 提取用例中的其他配置，如batch_size, seq_len等
        for key, value in case_data.items():
            if key not in ["inputs", "outputs", "attrs"]:
                other_configs[key] = value
        return other_configs
    
    def get_mapping_summary(self):
        """获取参数映射摘要"""
        summary = {
            "total_input_mappings": len(self.param_mapping.get("inputs", {})),
            "total_output_mappings": len(self.param_mapping.get("outputs", {})),
            "total_attr_mappings": len(self.param_mapping.get("attrs", {})),
            "input_mappings": self.param_mapping.get("inputs", {}),
            "output_mappings": self.param_mapping.get("outputs", {}),
            "attr_mappings": self.param_mapping.get("attrs", {}),
            "mapping_file_found": bool(self.param_mapping.get("inputs") or 
                                       self.param_mapping.get("outputs") or 
                                       self.param_mapping.get("attrs"))
        }
        return summary
    
    def apply_custom_mapping_logic(self, case_data, custom_logic_func):
        """
        应用自定义映射逻辑
        
        Args:
            case_data: 原始用例数据
            custom_logic_func: 自定义映射逻辑函数
                function(case_data, current_mapping) -> updated_mapping
        
        Returns:
            应用自定义逻辑后的映射
        """
        if callable(custom_logic_func):
            try:
                return custom_logic_func(case_data, self.param_mapping)
            except Exception as e:
                print(f"⚠️  应用自定义映射逻辑失败: {e}")
                return self.param_mapping
        return self.param_mapping
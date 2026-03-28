import csv
import os
from src.core.base_operator import BaseOperator

class {算子名}Operator(BaseOperator):
    """{算子名}算子白盒化分析"""
    
    def __init__(self, operator_dir):
        super().__init__()
        self.operator_dir = operator_dir
        self.dimensions_config = self._load_dimensions_config()
        
    def _load_dimensions_config(self):
        """加载分析维度配置文件"""
        dimensions = []
        
        # 搜索维度配置文件
        config_files = [
            f"whitebox_dimensions_{self.__class__.__name__.replace('Operator', '')}.csv",
            f"../config/whitebox_dimensions_{self.__class__.__name__.replace('Operator', '')}.csv",
            f"./whitebox_dimensions.csv"
        ]
        
        config_file = None
        for file in config_files:
            if os.path.exists(file):
                config_file = file
                break
        
        if config_file is None:
            # 提示用户提供配置文件
            print("❌ 未找到分析维度配置文件")
            print("请创建CSV文件，格式如下：")
            print("维度名称,备注/计算方法,可能枚举值")
            print("输入batch_size,从输入shape[0]获取,16,32,64,128")
            return []
        
        with open(config_file, 'r', encoding='utf-8') as f:
            reader = csv.reader(f)
            for row in reader:
                if len(row) >= 3:
                    dimension = {
                        "name": row[0].strip(),
                        "description": row[1].strip(),
                        "possible_values": [v.strip() for v in row[2].split(',')] if row[2] else []
                    }
                    dimensions.append(dimension)
        
        return dimensions
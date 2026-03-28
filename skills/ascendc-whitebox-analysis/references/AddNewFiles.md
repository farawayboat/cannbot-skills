# 单算子文件生成
参考下述命令生成单算子的用例读取、分核切分、覆盖率报告生成的初始文件。
```bash
# 创建算子特定目录
mkdir -p "data/${OPERATOR_NAME}_cases"
mkdir -p "result/${OPERATOR_NAME}"

# 创建算子特定解析器
cat > "src/parsers/${OPERATOR_NAME}_parser.py" << EOF
from src.core.base_parser import BaseParser

class ${OPERATOR_NAME}Parser(BaseParser):
    """${OPERATOR_NAME}算子测试用例解析器"""

    def load_cases(self, case_dir):
        # TODO: 实现${OPERATOR_NAME}算子的用例加载逻辑
        pass
EOF

# 创建算子特定分析类
cat > "src/operators/${OPERATOR_NAME}_operator.py" << EOF
from src.core.base_operator import BaseOperator

class ${OPERATOR_NAME}Operator(BaseOperator):
    """${OPERATOR_NAME}算子白盒化分析"""

    def analyze_tiling(self, case_config):
        # TODO: 实现${OPERATOR_NAME}的分核和tiling分析逻辑
        # 包括：1. 读取分核代码 2. 计算切分 3. 生成特征码
        pass
EOF

# 创建算子特定覆盖率分析
cat > "src/analysis/${OPERATOR_NAME}_analysis.py" << EOF
from src.core.base_analysis import BaseAnalysis

class ${OPERATOR_NAME}Analysis(BaseAnalysis):
    """${OPERATOR_NAME}算子覆盖率分析"""

    def generate_report(self, cases_data):
        # TODO: 实现${OPERATOR_NAME}的覆盖率计算和报告生成
        pass
EOF

# 复制用例文件
if [ -d "${CASE_DIR}" ]; then
    echo "📁 复制用例文件到 data/${OPERATOR_NAME}_cases/"
    cp "${CASE_DIR}"/*.json "data/${OPERATOR_NAME}_cases/" 2>/dev/null || echo "⚠️  无JSON文件可复制"
fi
```
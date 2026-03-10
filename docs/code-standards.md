# 代码规范

## Python 规范

遵循 [PEP 8](https://peps.python.org/pep-0008/)

### 命名约定

- 文件名: `skill_loader.py` (小写下划线)
- 类名: `SkillLoader` (大驼峰)
- 函数/方法: `load_skill()` (小写下划线)
- 常量: `MAX_RETRIES` (大写下划线)

### 类型注解

```python
from typing import Dict, Optional

def load_skill(skill_path: str) -> Dict[str, Any]:
    """加载技能配置"""
    pass
```

### 错误处理

```python
# ✅ 推荐
try:
    config = load_config(path)
except FileNotFoundError as e:
    logger.error(f"配置文件不存在: {path}")
    raise

# ❌ 避免
try:
    do_something()
except:
    pass
```

## 待办事项

- [ ] 建立代码质量检查流程

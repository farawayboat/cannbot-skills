# 环境配置详解

## 系统要求

### 硬件要求

| 组件 | 最低要求 | 推荐配置 |
|------|---------|---------|
| CPU | 16 核 | 32 核以上 |
| 内存 | 32 GB | 64 GB 以上 |
| 磁盘空间 | 50 GB | 100 GB 以上 |

### 软件要求

| 软件 | 最低版本 | 检查命令 |
|------|---------|---------|
| Python | 3.7.0 | `python --version` |
| GCC | 7.3.0 | `gcc --version` |
| CMake | 3.16.0 | `cmake --version` |

### 架构支持

- **支持**：X86_64 架构
- **不支持**：ARM 架构

---

## CANN Toolkit 安装

### 安装步骤

#### 1. 添加执行权限

```bash
chmod +x Ascend-cann-toolkit_${cann_version}_linux-x86.run
```

#### 2. 执行安装

```bash
# 默认安装路径
./Ascend-cann-toolkit_${cann_version}_linux-x86.run --install

# 或指定安装路径
./Ascend-cann-toolkit_${cann_version}_linux-x86.run --install --force --install-path=${install_path}
```

#### 3. 设置环境变量

```bash
source ${install_path}/cann/set_env.sh
```

### 验证安装

```bash
# 检查环境变量
echo $ASCEND_HOME_PATH

# 检查可执行文件
which cannutil
```

---

## 环境变量说明

### 主要环境变量

| 变量名 | 说明 |
|--------|------|
| `ASCEND_HOME_PATH` | CANN 安装路径 |
| `ASCEND_TOOLKIT_HOME` | Toolkit 安装路径 |
| `LD_LIBRARY_PATH` | 动态库搜索路径 |
| `PATH` | 可执行文件搜索路径 |

---

## 安全注意事项

1. **使用普通用户**：建议使用普通用户权限执行仿真工具
2. **文件权限**：确保输入文件 other 用户不可写
3. **生产环境**：本工具仅用于开发环境，不建议在生产环境使用

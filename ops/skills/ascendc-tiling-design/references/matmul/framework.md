# MatMul Tiling 实现框架

本文描述 matmul tiling 的代码组织逻辑，供 architect 设计 DESIGN.md 时参考。

## 执行流程

```
GetTilingData(m, n, k, dtype, transA, transB, tilingData)
  ├── 1. InitCompileInfo()   — 初始化硬件参数（含 fallback，见 constraints.md）
  ├── 2. InitShapeArgs()     — 初始化算子参数（m, n, k, dtype, 转置标志等）
  ├── 3. IsCapable()         — 判断本策略是否适用于当前输入
  ├── 4. DoOpTiling()        — 核心 tiling 计算（按策略实现，见 algorithms.md）
  ├── 5. PostTiling()        — 将 RunInfo 序列化到 TilingData 结构体
  └── 6. DumpTilingInfo()    — 打印 tiling data 字段用于调试
```

## 关键数据结构

```c++
namespace custom_tiling {

struct PlatformInfo {
    uint64_t aicNum, aivNum;
    uint64_t l1Size, l0aSize, l0bSize, l0cSize;
    uint64_t ubSize, l2Size, btSize;
    int      socVersion;
};

struct PerfParams {
    // HBM/L2 带宽、aic 频率等可变参数，见 constraints.md
};

struct MatmulArgs {
    uint64_t m, n, k;
    uint64_t mAligned, nAligned, kAligned; // ceil(x/16)*16
    MatmulDtype dtype;
    bool transA, transB;
};

struct MatmulRunInfo {
    // 中间计算结果 + 缓存的性能指标（访存系数、负载均衡率、CubeBound）
};

struct MatmulTilingData {
    uint64_t baseM, baseK, baseN;
    uint64_t mL1, kL1, nL1;
    uint64_t tailBaseM, tailBaseN; // 最后一轮二次负载均衡用
    bool     l0cDoubleBuf;
};

} // namespace custom_tiling
```

## 策略类层次

```c++
// 抽象基类（固定执行流程）
class MatmulTilingBase {
public:
    virtual ~MatmulTilingBase() = default;
    void SetSocVersion(const std::string& socVersion);
    void SetPerfParams(const PerfParams& params);
    bool GetTilingData(uint64_t m, uint64_t n, uint64_t k,
                       MatmulDtype dtype, bool transA, bool transB,
                       MatmulTilingData& tilingData);
    virtual std::string GetStrategyName() const = 0;
    static uint64_t AlignUp(uint64_t val, uint64_t align);

protected:
    void InitCompileInfo();
    void InitShapeArgs(...);
    virtual bool IsCapable()      = 0;
    virtual void DoOpTiling()     = 0;
    virtual void PostTiling(MatmulTilingData& tilingData) = 0;
    virtual void DumpTilingInfo() = 0;

    PlatformInfo  platformInfo_;
    PerfParams    perfParams_;
    MatmulArgs    args_;
    MatmulRunInfo runInfo_;
    std::string   socVersion_;
};

// Basic 策略（priority = 100，保底策略）
class MatmulBasicTiling : public MatmulTilingBase {
    std::string GetStrategyName() const override { return "Basic"; }
    bool IsCapable() override;   // 填入策略适用条件
    void DoOpTiling() override;  // 按 algorithms.md 实现
    void PostTiling(MatmulTilingData& tilingData) override;
    void DumpTilingInfo() override;
};
```

## 策略工厂

构建策略工厂 `MatmulTilingFactory`（单例），将策略按优先级注册到策略列表（数值越小优先级越高）。输入 shape 后，按优先级遍历策略，命中后展开计算。

```c++
// 手动注册（静态库场景使用，避免链接器丢弃编译单元导致静态初始化不执行）
MatmulTilingFactory::GetInstance().RegisterStrategy(
    100, "Basic", []() -> std::unique_ptr<MatmulTilingBase> {
        return std::make_unique<MatmulBasicTiling>();
    });

// 调用入口
MatmulTilingData td;
MatmulTilingFactory::GetInstance().ComputeTiling(
    m, n, k, MatmulDtype::FP16, transA, transB, td, "Ascend950");
```

> Basic 策略 priority = 100 作为保底策略，保证任何输入都有 tiling data 返回。新增高优先级策略时选择更小的 priority 值。

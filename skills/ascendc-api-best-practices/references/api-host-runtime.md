# Host 侧 Runtime API 使用规范

> **适用范围**：Kernel 直调模式下的 Host 侧代码（`.asc` 中的 `main()` 函数）

---

## 1. 设备初始化 API 调用顺序 ⚠️ **强制**

### 1.1 aclrtGetDeviceResLimit 调用要求

**规则**：`aclrtGetDeviceResLimit` **必须**在 `aclrtSetDevice` 之后调用

**原因**：获取设备资源前必须先设置设备上下文

**正确示例**：
```cpp
int32_t main() {
    // 1. 初始化 ACL
    aclError ret = aclrtSetDevice(deviceId);
    if (ret != ACL_SUCCESS) {
        printf("aclrtSetDevice failed, ret=%d\n", ret);
        return ret;
    }

    // 2. 获取设备核数（必须在 aclrtSetDevice 之后）
    uint32_t availableCoreNum = 8;
    ret = aclrtGetDeviceResLimit(deviceId, ACL_RT_DEV_RES_VECTOR_CORE, &availableCoreNum);
    if (ret != ACL_SUCCESS) {
        printf("aclrtGetDeviceResLimit failed, ret=%d\n", ret);
        aclrtResetDevice(deviceId);
        return ret;
    }

    // 3. 计算使用核数
    uint32_t usedNumBlocks = (totalRows < availableCoreNum) ? totalRows : availableCoreNum;

    // 4. 后续处理...
}
```

**错误示例**：
```cpp
int32_t main() {
    // ❌ 错误：未调用 aclrtSetDevice 就调用 aclrtGetDeviceResLimit
    uint32_t availableCoreNum = 8;
    aclError ret = aclrtGetDeviceResLimit(deviceId, ACL_RT_DEV_RES_VECTOR_CORE, &availableCoreNum);
    // 可能返回错误或获取到错误值
}
```

---

## 2. 常见错误

| 错误类型 | 错误示例 | 后果 | 正确做法 |
|---------|---------|------|---------|
| **调用顺序错误** | 未调用 `aclrtSetDevice` 就调用 `aclrtGetDeviceResLimit` | 获取核数失败或返回错误值 | 先 `aclrtSetDevice`，再获取资源 |
| **写死核数** | `uint32_t numBlocks = 8;` | 不同设备性能不匹配 | 使用 `aclrtGetDeviceResLimit` 动态获取 |

---

## 3. 完整 Host 侧初始化流程

```cpp
int32_t main() {
    // Step 1: 设置设备
    int32_t deviceId = 0;
    aclError ret = aclrtSetDevice(deviceId);
    CHECK_ACL(ret);

    // Step 2: 获取设备资源
    uint32_t availableCoreNum = 8;
    ret = aclrtGetDeviceResLimit(deviceId, ACL_RT_DEV_RES_VECTOR_CORE, &availableCoreNum);
    CHECK_ACL(ret);

    // Step 3: 分配 GM 内存
    size_t gmSize = ...;
    void* gmPtr = nullptr;
    ret = aclrtMalloc(&gmPtr, gmSize, ACL_MEM_MALLOC_HUGE_FIRST);
    CHECK_ACL(ret);

    // Step 4: 计算 Tiling 参数
    MyTilingData tiling;
    computeTiling(tiling, totalRows, availableCoreNum);

    // Step 5: 启动 Kernel
    KernelCall(..., (uint8_t*)&tiling);

    // Step 6: 清理资源
    aclrtFree(gmPtr);
    aclrtResetDevice(deviceId);

    return 0;
}
```

---

## 4. 相关文档

- **代码审查检查项**：[code-review-checklist.md](../../ascendc-kernel-develop-workflow/references/code-review-checklist.md) §0.2.1

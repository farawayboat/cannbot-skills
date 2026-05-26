/**
 * Stub implementations for CANN framework symbols
 * used by the tiling data macros (BEGIN_TILING_DATA_DEF, etc.)
 */

#include <cstdlib>
#include <cstring>
#include <map>
#include <memory>
#include "register/tilingdata_base.h"

namespace optiling {

// --- TilingDef stubs ---

void TilingDef::InitData() {
    if (data_size_ > 0) {
        data_ptr_ = new (std::nothrow) uint8_t[data_size_]();
        if (data_ptr_ != nullptr) {
            inited_data_ptr = false;
        }
    }
}

void TilingDef::CheckAlignAndGenPlaceHolder(const char *name, size_t typeSize) {
    // Stub: no alignment check needed for standalone demo
    (void)name;
    (void)typeSize;
}

void TilingDef::SaveToBuffer(void *pdata, size_t capacity) {
    if (pdata == nullptr || capacity < data_size_) return;
    if (data_ptr_ != nullptr) {
        memcpy(pdata, data_ptr_, data_size_);
    }
    for (auto &pair : saveBufferPtr) {
        if (pair.first != nullptr) {
            size_t offset = pair.second;
            if (offset + sizeof(void*) <= capacity) {
                memcpy(static_cast<uint8_t*>(pdata) + offset, &pair.first, sizeof(void*));
            }
        }
    }
}

std::vector<FieldInfo> TilingDef::GetFieldInfo() const {
    return field_info_;
}

const char* TilingDef::GetTilingClassName() const {
    return class_name_;
}

size_t TilingDef::GetDataSize() const {
    return data_size_;
}

void TilingDef::SetDataPtr(void *dataPtr) {
    data_ptr_ = static_cast<uint8_t*>(dataPtr);
    inited_data_ptr = true;
}

void TilingDef::GeLogError(const std::string& str) const {
    fprintf(stderr, "[TilingDef Error] %s\n", str.c_str());
}

// --- CTilingDataClassFactory stubs ---

CTilingDataClassFactory& CTilingDataClassFactory::GetInstance() {
    static CTilingDataClassFactory instance;
    return instance;
}

void CTilingDataClassFactory::RegisterTilingData(const char *op_type,
                                                  const TilingDataConstructor constructor) {
    instance_[op_type] = constructor;
}

std::shared_ptr<TilingDef> CTilingDataClassFactory::CreateTilingDataInstance(const char *op_type) {
    auto it = instance_.find(op_type);
    if (it != instance_.end()) {
        return it->second();
    }
    return nullptr;
}

} // namespace optiling

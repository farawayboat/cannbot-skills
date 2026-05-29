/**
 * Copyright (c) 2026 Huawei Technologies Co., Ltd.
 * This program is free software, you can redistribute it and/or modify it under the terms and conditions of
 * CANN Open Software License Agreement Version 2.0 (the "License").
 * Please refer to the License for details. You may not use this file except in compliance with the License.
 * THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND, EITHER EXPRESS OR IMPLIED,
 * INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT, MERCHANTABILITY, OR FITNESS FOR A PARTICULAR PURPOSE.
 * See LICENSE in the root of the software repository for the full text of the License.
 */

#include "tiling_case_executor.h"
#include <algorithm>
#include <cstdlib>
#include <cstring>
#include <gtest/gtest.h>
#include "platform/platform_infos_def.h"
#include "base/registry/op_impl_space_registry_v2.h"

#define STR_IMPL(x) #x
#define STR(x) STR_IMPL(x)
#define DO_TILING(tilingContextPara)                                                                                   \
    auto contextFaker = gert::TilingContextFaker();                                                                    \
    size_t inputNum = tilingContextPara.inputTensorDesc_.size();                                                       \
    size_t outputNum = tilingContextPara.outputTensorDesc_.size();                                                     \
    if (tilingContextPara.inputInstanceNum_.size() != 0 || tilingContextPara.outputInstanceNum_.size() != 0) {         \
        contextFaker.IrInstanceNum(tilingContextPara.inputInstanceNum_, tilingContextPara.outputInstanceNum_);         \
    } else {                                                                                                           \
        contextFaker.NodeIoNum(inputNum, outputNum);                                                                   \
    }                                                                                                                  \
    std::vector<gert::Tensor *> inputTensors = {};                                                                     \
    std::vector<gert::Tensor *> outputTensors = {};                                                                    \
    std::vector<std::unique_ptr<gert::Tensor>> inputTensorsKeepAlive = {};                                             \
    std::vector<std::unique_ptr<gert::Tensor>> outputTensorsKeepAlive = {};                                            \
    for (size_t index = 0; index < inputNum; index++) {                                                                \
        std::unique_ptr<gert::Tensor> curTensor = std::make_unique<gert::Tensor>(                                      \
            tilingContextPara.inputTensorDesc_[index].shape_,                                                          \
            gert::StorageFormat(tilingContextPara.inputTensorDesc_[index].format_,                                     \
             tilingContextPara.inputTensorDesc_[index].format_,                                                        \
             gert::ExpandDimsType()),                                                                                  \
            gert::TensorPlacement::kOnHost,                                                                            \
            tilingContextPara.inputTensorDesc_[index].dtype_,                                                          \
            tilingContextPara.inputTensorDesc_[index].isConst_ ?                                                       \
            tilingContextPara.inputTensorDesc_[index].constValue_:                                                     \
            nullptr);                                                                                                  \
        inputTensors.push_back(curTensor.get());                                                                       \
        inputTensorsKeepAlive.push_back(std::move(curTensor));                                                         \
    }                                                                                                                  \
    for (size_t index = 0; index < outputNum; index++) {                                                               \
        std::unique_ptr<gert::Tensor> curTensor = std::make_unique<gert::Tensor>(                                      \
            tilingContextPara.outputTensorDesc_[index].shape_,                                                         \
            gert::StorageFormat(tilingContextPara.outputTensorDesc_[index].format_,                                    \
             tilingContextPara.outputTensorDesc_[index].format_,                                                       \
             gert::ExpandDimsType()),                                                                                  \
            gert::TensorPlacement::kOnHost,                                                                            \
            tilingContextPara.outputTensorDesc_[index].dtype_,                                                         \
            tilingContextPara.outputTensorDesc_[index].isConst_ ?                                                      \
            tilingContextPara.outputTensorDesc_[index].constValue_:                                                    \
            nullptr);                                                                                                  \
        outputTensors.push_back(curTensor.get());                                                                      \
        outputTensorsKeepAlive.push_back(std::move(curTensor));                                                        \
    }                                                                                                                  \
    contextFaker.InputTensors(inputTensors).OutputTensors(outputTensors);                                              \
    for (auto& attrInfo : tilingContextPara.attrs_) {                                                                  \
        switch (attrInfo.attr_.type_) {                                                                                \
            case Ops::Math::AnyValue::ValueType::VT_BOOL: {                                                            \
                contextFaker.Attr(attrInfo.attrName_, *reinterpret_cast<bool*>(attrInfo.attr_.valuePtr_.get()));       \
                break;}                                                                                                \
            case Ops::Math::AnyValue::ValueType::VT_INT: {                                                             \
                contextFaker.Attr(attrInfo.attrName_, *reinterpret_cast<int64_t*>(attrInfo.attr_.valuePtr_.get()));    \
                break;}                                                                                                \
            case Ops::Math::AnyValue::ValueType::VT_FLOAT: {                                                           \
                contextFaker.Attr(attrInfo.attrName_, *reinterpret_cast<float*>(attrInfo.attr_.valuePtr_.get()));      \
                break;}                                                                                                \
            case Ops::Math::AnyValue::ValueType::VT_STRING: {                                                          \
                contextFaker.Attr(attrInfo.attrName_, ge::AscendString(reinterpret_cast<std::string*>(attrInfo.attr_.valuePtr_.get())->c_str()));\
                break;}                                                                                                \
            case Ops::Math::AnyValue::ValueType::VT_LIST_BOOL: {                                                       \
                contextFaker.Attr(attrInfo.attrName_, *reinterpret_cast<std::vector<bool>*>(attrInfo.attr_.valuePtr_.get()));\
                break;}                                                                                                \
            case Ops::Math::AnyValue::ValueType::VT_LIST_INT: {                                                        \
                contextFaker.Attr(attrInfo.attrName_, *reinterpret_cast<std::vector<int64_t>*>(attrInfo.attr_.valuePtr_.get()));\
                break;}                                                                                                \
            case Ops::Math::AnyValue::ValueType::VT_LIST_LIST_INT: {                                                   \
                contextFaker.Attr(attrInfo.attrName_, *reinterpret_cast<std::vector<std::vector<int64_t>>*>(attrInfo.attr_.valuePtr_.get()));\
                break;}                                                                                                \
            case Ops::Math::AnyValue::ValueType::VT_LIST_FLOAT: {                                                      \
                contextFaker.Attr(attrInfo.attrName_, *reinterpret_cast<std::vector<float>*>(attrInfo.attr_.valuePtr_.get()));\
                break;}                                                                                                \
            default:                                                                                                   \
                std::cout << "[ERROR]" << __FILE__ << ":" << __LINE__ << "The ValueType " << attrInfo.attr_.type_ << "is not supported!" << std::endl;\
        }                                                                                                              \
    }                                                                                                                  \
    fe::PlatFormInfos platformInfo;                                                                                    \
    platformInfo.Init();                                                                                               \
    auto tilingData = gert::TilingData::CreateCap(tilingContextPara.tilingDataSize_);                                  \
    auto workspace = gert::ContinuousVector::Create<size_t>(4096);                                                     \
    auto contextHolder = contextFaker.SetOpType(tilingContextPara.opName_.c_str())                                     \
                                     .CompileInfo(tilingContextPara.compileInfo_)                                      \
                                     .PlatformInfo(reinterpret_cast<char*>(&platformInfo))                             \
                                     .TilingData(tilingData.get())                                                     \
                                     .Workspace(reinterpret_cast<gert::ContinuousVector *>(workspace.get()))           \
                                     .Build();                                                                         \
    string compileInfoStringPrefix = R"({"hardware_info": {"BT_SIZE": 0, "load3d_constraints": "1", "Intrinsic_fix_pipe_l0c2out": false, "Intrinsic_data_move_l12ub": true, "Intrinsic_data_move_l0c2ub": true, "Intrinsic_data_move_out2l1_nd2nz": false, "UB_SIZE": )";\
    string compileInfoStringMiddle = R"(, "L2_SIZE": 33554432, "L1_SIZE": 524288, "L0A_SIZE": 65536, "L0B_SIZE": 65536, "L0C_SIZE": 131072, "CORE_NUM": )";\
    map<string, string> socToUpper = {                                                                                  \
        {"ascend910b", "Ascend910B"},                                                                                   \
        {"ascend910_93", "Ascend910_93"},                                                                               \
        {"ascend950", "Ascend950"},                                                                                     \
        {"ascend310p", "Ascend310P"},                                                                                   \
        {"ascend910", "Ascend910"},                                                                                     \
        {"ascend310b", "Ascend310B"},                                                                                   \
        {"ascend610lite", "Ascend610Lite"},                                                                             \
        {"ascend031", "Ascend031"},                                                                                     \
        {"ascend035", "Ascend035"},                                                                                     \
        {"kirinx90", "KrinX90"},                                                                                        \
        {"kirin9030", "Kirin9030"},                                                                                     \
        {"mc62cm12a", "MC62CM12A"}                                                                                      \
    };                                                                                                                 \
    std::string buildSocVersion = STR(BUILD_SOC_VERSION);                                                              \
    if (!buildSocVersion.empty())                                                                                      \
    {                                                                                                                  \
        buildSocVersion = socToUpper[buildSocVersion];                                                                 \
    }                                                                                                                  \
    string compileInfoStringSuffix = R"(, "socVersion":)" R"(")" + buildSocVersion + R"("} })";                        \
    string compileInfoString = compileInfoStringPrefix +                                                               \
                                std::to_string(tilingContextPara.ubSize_) +                                             \
                                compileInfoStringMiddle +                                                               \
                                std::to_string(tilingContextPara.coreNum_) +                                            \
                                compileInfoStringSuffix;                                                                \
    map<string, string> socToArch = {                                                                                  \
        {"Ascend310P", "2002"},                                                                                        \
        {"Ascend910B", "2201"},                                                                                        \
        {"Ascend910_93", "2201"},                                                                                      \
        {"Ascend950", "3510"},                                                                                         \
        {"Ascend910", "1001"}                                                                                          \
    };                                                                                                                 \
    map<string, string> socInfos;                                                                                      \
    map<string, string> aicoreSpec;                                                                                    \
    map<string, string> intrinsics;                                                                                    \
    map<string, string> socversions = {                                                                                \
        {"NpuArch", socToArch[buildSocVersion]}, {"Short_SoC_version", buildSocVersion}};                              \
    GetPlatFormInfos(compileInfoString.c_str(), socInfos, aicoreSpec, intrinsics);                                     \
    auto tilingContext = contextHolder.GetContext();                                                                   \
    tilingContext->GetPlatformInfo()->SetPlatformRes("SoCInfo", socInfos);                                             \
    tilingContext->GetPlatformInfo()->SetPlatformRes("AICoreSpec", aicoreSpec);                                        \
    tilingContext->GetPlatformInfo()->SetCoreNumByCoreType("AICore");                                                  \
    tilingContext->GetPlatformInfo()->SetPlatformRes("AICoreintrinsicDtypeMap", intrinsics);                           \
    tilingContext->GetPlatformInfo()->SetPlatformRes("version", socversions);                                          \
    auto spaceRegistry = gert::DefaultOpImplSpaceRegistryV2::GetInstance().GetSpaceRegistry();                         \
    if (spaceRegistry == nullptr) {                                                                                   \
        throw std::invalid_argument("not found spaceRegistry");                                           \
    }                                                                                                                  \
    auto functionStruct = spaceRegistry->GetOpImpl(tilingContextPara.opName_.c_str());                                 \
    if (functionStruct == nullptr) {                                                                                   \
        throw std::invalid_argument("not found "+tilingContextPara.opName_);                                           \
    }                                                                                                                  \
    auto tilingFunc =functionStruct->tiling;                                                                           \
    auto tilingRet = tilingFunc(tilingContext);

template <typename T>
static string to_string(void* buf, size_t size) {
    string result;
    const T* data = reinterpret_cast<const T*>(buf);
    size_t len = size / sizeof(T);
    for (size_t i = 0; i < len; i++) {
        result += std::to_string(data[i]);
        result += " ";
    }
    return result;
}

// Simple helper to extract a numeric value from a JSON-like string
// Example: extractNum("UB_SIZE", "\"UB_SIZE\": 262144") returns true and sets val=262144
static bool extractNum(const string& key, const string& jsonStr, uint32_t& val) {
    string searchKey = "\"" + key + "\":";
    size_t pos = jsonStr.find(searchKey);
    if (pos == string::npos) return false;
    pos += searchKey.length();
    while (pos < jsonStr.length() && (jsonStr[pos] == ' ' || jsonStr[pos] == '\t')) pos++;
    char* end = nullptr;
    long result = strtol(jsonStr.c_str() + pos, &end, 10);
    if (end == jsonStr.c_str() + pos) return false;
    val = static_cast<uint32_t>(result);
    return true;
}

// Simple helper to extract a string value from a JSON-like string
static bool extractStr(const string& key, const string& jsonStr, string& val) {
    string searchKey = "\"" + key + "\":";
    size_t pos = jsonStr.find(searchKey);
    if (pos == string::npos) return false;
    pos += searchKey.length();
    while (pos < jsonStr.length() && (jsonStr[pos] == ' ' || jsonStr[pos] == '\t')) pos++;
    if (pos >= jsonStr.length() || jsonStr[pos] != '"') return false;
    pos++; // skip opening quote
    size_t end = jsonStr.find('"', pos);
    if (end == string::npos) return false;
    val = jsonStr.substr(pos, end - pos);
    return true;
}

static void GetPlatFormInfos(const char* compileInfoStr, map<string, string>& socInfos, map<string, string>& aicoreSpec,
                             map<string, string>& intrinsics) {
    string jsonStr = compileInfoStr ? string(compileInfoStr) : "";

    // Default values
    socInfos["core_type_list"] = "AICore";

    // Extract CORE_NUM
    uint32_t coreNum = 32;
    extractNum("CORE_NUM", jsonStr, coreNum);
    socInfos["ai_core_cnt"] = to_string(coreNum);

    // Extract L2_SIZE
    uint32_t l2Size = 33554432;
    extractNum("L2_SIZE", jsonStr, l2Size);
    socInfos["l2_size"] = to_string(l2Size);

    // AICoreSpec
    aicoreSpec["cube_freq"] = "cube_freq";

    uint32_t ubSize = 262144;
    extractNum("UB_SIZE", jsonStr, ubSize);
    aicoreSpec["ub_size"] = to_string(ubSize);

    uint32_t l0aSize = 65536;
    extractNum("L0A_SIZE", jsonStr, l0aSize);
    aicoreSpec["l0_a_size"] = to_string(l0aSize);

    uint32_t l0bSize = 65536;
    extractNum("L0B_SIZE", jsonStr, l0bSize);
    aicoreSpec["l0_b_size"] = to_string(l0bSize);

    uint32_t l0cSize = 262144;
    extractNum("L0C_SIZE", jsonStr, l0cSize);
    aicoreSpec["l0_c_size"] = to_string(l0cSize);

    uint32_t l1Size = 1048576;
    extractNum("L1_SIZE", jsonStr, l1Size);
    aicoreSpec["l1_size"] = to_string(l1Size);

    uint32_t btSize = 0;
    extractNum("BT_SIZE", jsonStr, btSize);
    aicoreSpec["bt_size"] = to_string(btSize);

    string load3d = "1";
    extractStr("load3d_constraints", jsonStr, load3d);
    aicoreSpec["load3d_constraints"] = load3d;

    // Intrinsics
    string keys[] = {"Intrinsic_data_move_l12ub", "Intrinsic_data_move_l0c2ub",
                     "Intrinsic_fix_pipe_l0c2out", "Intrinsic_data_move_out2l1_nd2nz",
                     "Intrinsic_matmul_ub_to_ub", "Intrinsic_conv_ub_to_ub",
                     "Intrinsic_data_move_l12bt"};
    for (const string& key : keys) {
        // Check if key exists and is true
        string searchKey = "\"" + key + "\":";
        size_t pos = jsonStr.find(searchKey);
        if (pos != string::npos) {
            pos += searchKey.length();
            while (pos < jsonStr.length() && (jsonStr[pos] == ' ' || jsonStr[pos] == '\t')) pos++;
            if (pos < jsonStr.length() && (jsonStr.substr(pos, 4) == "true" || jsonStr.substr(pos, 4) == "True")) {
                intrinsics[key] = (key.find("Intrinsic_data_move_l12bt") != string::npos) ? "bf16" : "float16";
            }
        }
    }
}

void ExecuteTestCase(const gert::TilingContextPara& tilingContextPara, 
                     ge::graphStatus                expectResult,
                     uint64_t                       expectTilingKey, 
                     const string&                  expectTilingData,
                     const std::vector<size_t>&     expectWorkspaces)
{
    DO_TILING(tilingContextPara);

    EXPECT_EQ(tilingRet, expectResult);
    if (expectResult == ge::GRAPH_FAILED) {
        return;
    }

    size_t workspaceCount = tilingContext->GetWorkspaceNum();
    if (workspaceCount > 0) {
        ASSERT_EQ(workspaceCount, expectWorkspaces.size());
        auto workspaceSizes = tilingContext->GetWorkspaceSizes(workspaceCount);
        for (size_t i = 0; i < workspaceCount; i++) {
            ASSERT_EQ(workspaceSizes[i], expectWorkspaces[i]);
        }
    }

    auto tilingKeyResult = tilingContext->GetTilingKey();
    ASSERT_EQ(tilingKeyResult, expectTilingKey);

    if (expectTilingData == EMPTY_EXPECT_TILING_DATA) {
        return;
    }
    auto rawTilingData = tilingContext->GetRawTilingData();
    auto tilingDataResult = to_string<int64_t>(rawTilingData->GetData(), rawTilingData->GetDataSize());
    EXPECT_EQ(tilingDataResult, expectTilingData);
}

void ExecuteTestCase(const gert::TilingContextPara& tilingContextPara,
                     ge::graphStatus                expectResult,
                     uint64_t                       expectTilingKey,
                     const std::vector<size_t>&     expectWorkspaces)
{
    ExecuteTestCase(tilingContextPara, expectResult, expectTilingKey, EMPTY_EXPECT_TILING_DATA, expectWorkspaces);
}

bool ExecuteTiling(const gert::TilingContextPara& tilingContextPara, TilingInfo& tilingInfo)
{
    DO_TILING(tilingContextPara);

    if (tilingRet != ge::GRAPH_SUCCESS) {
        return false;
    }
    
    tilingInfo.tilingKey = tilingContext->GetTilingKey();
    tilingInfo.blockNum = tilingContext->GetBlockDim();
    size_t workspaceCount = tilingContext->GetWorkspaceNum();
    if (workspaceCount > 0) {
        auto workSpaceSizes = tilingContext->GetWorkspaceSizes(workspaceCount);
        for (size_t i = 0; i < workspaceCount; i++) {
            tilingInfo.workspaceSizes.push_back(workSpaceSizes[i]);
        }
    }
    auto rawTilingData = tilingContext->GetRawTilingData();
    tilingInfo.tilingData = std::make_unique<uint8_t[]>(rawTilingData->GetDataSize());
    tilingInfo.tilingDataSize = rawTilingData->GetDataSize();
    std::copy_n(static_cast<const uint8_t*>(rawTilingData->GetData()), rawTilingData->GetDataSize(), tilingInfo.tilingData.get());

    return true;
}

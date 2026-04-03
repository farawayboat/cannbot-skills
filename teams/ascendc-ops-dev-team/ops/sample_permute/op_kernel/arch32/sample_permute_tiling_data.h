#ifndef _SAMPLE_PERMUTE_TILING_DATA_H_
#define _SAMPLE_PERMUTE_TILING_DATA_H_

struct SamplePermuteTilingData {
    int64_t m = 0;              // 输入行数 = 输出列数
    int64_t n = 0;              // 输入列数 = 输出行数
    int64_t rowsPerCore = 0;    // 每个 core 处理的输出行数
    int64_t tailRows = 0;       // 尾核行数
    int64_t chunkSize = 0;      // 每次处理的 m 方向元素数（全载时 = m）
    int64_t chunkNum = 0;       // 分块数（全载时 = 1）
    int64_t tailChunkSize = 0;  // 尾块大小
};

#endif // _SAMPLE_PERMUTE_TILING_DATA_H_

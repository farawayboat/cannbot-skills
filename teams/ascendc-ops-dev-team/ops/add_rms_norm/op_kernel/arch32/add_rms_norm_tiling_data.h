#ifndef _ADD_RMS_NORM_TILING_DATA_H_
#define _ADD_RMS_NORM_TILING_DATA_H_

struct AddRmsNormTilingData {
    int64_t totalRows = 0;        // total rows (batch * seq_len or N)
    int64_t hiddenSize = 0;       // last dimension size H
    int64_t rowsPerCore = 0;      // rows per core
    int64_t tailRows = 0;         // rows for tail core
    int64_t chunkSize = 0;        // elements per chunk (= hiddenSize when full-load)
    int64_t chunkNum = 0;         // number of chunks (= 1 when full-load)
    int64_t tailChunkSize = 0;    // elements in last chunk
    float epsilon = 0.0f;         // epsilon for numerical stability
};

#endif // _ADD_RMS_NORM_TILING_DATA_H_

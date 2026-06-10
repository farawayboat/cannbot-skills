#ifndef FLASH_ATTENTION_CUBE_H
#define FLASH_ATTENTION_CUBE_H

#include "kernel_operator.h"
#include "matmul_tile.h"
#include "utils/flash_attention_tiling.h"
#include "kernel_common.h"
#include "workspace_queue.h"

using namespace AscendC;

template <typename QType>
class FlashAttentionCube {
    static constexpr uint32_t C0 = 32 / sizeof(QType);  // 16

public:
    __aicore__ inline FlashAttentionCube() {}

    __aicore__ inline void Init(const FlashAttentionTiling &tiling,
                                GlobalTensor<QType> &qGm, GlobalTensor<QType> &kGm, GlobalTensor<QType> &vGm,
                                GlobalTensor<float> &wsSGm, GlobalTensor<QType> &wsPGm,
                                GlobalTensor<float> &wsOGm)
    {
        tiling_ = tiling;
        qGm_ = qGm;
        kGm_ = kGm;
        vGm_ = vGm;
        wsSGm_ = wsSGm;
        wsPGm_ = wsPGm;
        wsOGm_ = wsOGm;
        dimAlign_ = AlignUp(tiling_.dim, C0);
        sQueue_.Init(wsSGm_, BLOCK_M * BLOCK_N, SIG_S_READY, SIG_S_FREE);
        pQueue_.Init(wsPGm_, BLOCK_M * BLOCK_N, SIG_P_READY, SIG_P_FREE);
        oQueue_.Init(wsOGm_, BLOCK_M * dimAlign_, SIG_O_READY, SIG_O_FREE);
    }

    __aicore__ inline void InitBuffers(TPipe &pipe)
    {
        uint32_t dim = tiling_.dim;
        pipe.InitBuffer(qBufL1_, BLOCK_M * dim * sizeof(QType));
        pipe.InitBuffer(kvBufL1_, BLOCK_N * dim * sizeof(QType));
        pipe.InitBuffer(pBufL1_, BLOCK_M * BLOCK_N * sizeof(QType));
        pipe.InitBuffer(queL0A_, 2, BLOCK_M * BASE_K * sizeof(QType));
        pipe.InitBuffer(queL0B_, 2, BASE_K * BLOCK_N * sizeof(QType));
        pipe.InitBuffer(queL0C_, 1, BLOCK_M * BASE_K * sizeof(float));
        pQueue_.InitFreeSlotsMte2();
    }

    __aicore__ inline void LoadQ(int bz, int by, int bx)
    {
        uint32_t dim = tiling_.dim;
        uint32_t qSeqLen = tiling_.qSeqLen;
        uint64_t qOffset = ((uint64_t)bz * tiling_.heads * qSeqLen
                          + (uint64_t)by * qSeqLen
                          + (uint64_t)bx * BLOCK_M) * dim;
        LocalTensor<QType> qL1 = qBufL1_.Get<QType>();
        LoadNdGmToNzL1(qL1, qGm_[qOffset], BLOCK_M, dim, dim);
        SetWaitFlag<HardEvent::MTE2_MTE1>();
    }

    // BMM1: S = Q @ K^T  (S shape: BLOCK_M x BLOCK_N)
    // For the tail KV tile, kvRows < BLOCK_N; we load only kvRows rows from GM
    // and use kvRowsAlign as the k-dimension in Mmad.
    __aicore__ inline void ComputeMM1(int bz, int by, int t)
    {
        auto sSlot = sQueue_.ProducerAcquire();
        uint32_t dim      = tiling_.dim;
        uint32_t kvSeqLen = tiling_.kvSeqLen;
        uint32_t tailValid = tiling_.tailValid;

        uint32_t rowStart  = t * BLOCK_N;
        // Actual rows of K available in GM for this tile
        uint32_t kvRows      = (tailValid != 0 && rowStart + BLOCK_N > kvSeqLen) ? tailValid : BLOCK_N;
        uint32_t kvRowsAlign = AlignUp(kvRows, C0);

        LocalTensor<QType> kvL1 = kvBufL1_.Get<QType>();
        uint64_t kOffset = ((uint64_t)bz * tiling_.heads * kvSeqLen
                          + (uint64_t)by * kvSeqLen
                          + (uint64_t)rowStart) * dim;
        // Load kvRows rows; NZ layout dstNzC0Stride = kvRowsAlign
        LoadNdGmToNzL1(kvL1, kGm_[kOffset], kvRows, dim, dim, kvRowsAlign);

        SetWaitFlag<HardEvent::MTE2_MTE1>();

        LocalTensor<float> cL0  = queL0C_.AllocTensor<float>();
        LocalTensor<QType>  qL1  = qBufL1_.Get<QType>();

        uint32_t kTiles      = dim / BASE_K;
        uint32_t mActAlign   = AlignUp(BLOCK_M, C0);   // Q rows aligned

        for (uint32_t ki = 0; ki < kTiles; ki++) {
            // Load Q slice -> L0A
            SetWaitFlag<HardEvent::M_MTE1>();
            LocalTensor<QType> aL0 = queL0A_.AllocTensor<QType>();
            {
                uint64_t qL1Off = (uint64_t)ki * BLOCK_M * BASE_K;
                for (uint32_t i = 0; i < mActAlign / C0; i++) {
                    LoadData2DParams p;
                    p.startIndex  = i;
                    p.repeatTimes = BASE_K / C0;
                    p.srcStride   = mActAlign / C0;
                    p.dstGap      = 0;
                    p.ifTranspose = false;
                    LoadData(aL0[C0 * i * BASE_K], qL1[qL1Off], p);
                }
            }
            queL0A_.EnQue(aL0);

            // Load K slice (NZ, kvRowsAlign cols) -> L0B
            SetWaitFlag<HardEvent::M_MTE1>();
            LocalTensor<QType> bL0 = queL0B_.AllocTensor<QType>();
            {
                uint64_t kL1Off = (uint64_t)ki * kvRowsAlign * BASE_K;
                LoadData2DParams p;
                p.startIndex  = 0;
                p.repeatTimes = (BASE_K / C0) * (kvRowsAlign / C0);
                p.srcStride   = 1;
                p.dstGap      = 0;
                p.ifTranspose = false;
                LoadData(bL0, kvL1[kL1Off], p);
            }
            queL0B_.EnQue(bL0);

            aL0 = queL0A_.DeQue<QType>();
            bL0 = queL0B_.DeQue<QType>();

            MmadParams mp;
            mp.m = BLOCK_M;
            mp.n = kvRowsAlign;   // k-dim of S = actual KV rows (aligned)
            mp.k = BASE_K;
            mp.cmatrixInitVal = (ki == 0);
            mp.cmatrixSource  = false;
            SetWaitFlag<HardEvent::MTE1_M>();
            PipeBarrier<PIPE_M>();
            Mmad(cL0, aL0, bL0, cL0, mp);
            queL0A_.FreeTensor(aL0);
            queL0B_.FreeTensor(bL0);
        }

        uint32_t kRemain = dim % BASE_K;
        if (kRemain > 0) {
            uint32_t kAligned = AlignUp(kRemain, C0);

            SetWaitFlag<HardEvent::M_MTE1>();
            LocalTensor<QType> aL0 = queL0A_.AllocTensor<QType>();
            {
                uint64_t qL1Off = (uint64_t)kTiles * BLOCK_M * BASE_K;
                for (uint32_t i = 0; i < mActAlign / C0; i++) {
                    LoadData2DParams p;
                    p.startIndex  = i;
                    p.repeatTimes = kAligned / C0;
                    p.srcStride   = mActAlign / C0;
                    p.dstGap      = 0;
                    p.ifTranspose = false;
                    LoadData(aL0[C0 * i * kAligned], qL1[qL1Off], p);
                }
            }
            queL0A_.EnQue(aL0);

            SetWaitFlag<HardEvent::M_MTE1>();
            LocalTensor<QType> bL0 = queL0B_.AllocTensor<QType>();
            {
                uint64_t kL1Off = (uint64_t)kTiles * kvRowsAlign * BASE_K;
                LoadData2DParams p;
                p.startIndex  = 0;
                p.repeatTimes = (kAligned / C0) * (kvRowsAlign / C0);
                p.srcStride   = 1;
                p.dstGap      = 0;
                p.ifTranspose = false;
                LoadData(bL0, kvL1[kL1Off], p);
            }
            queL0B_.EnQue(bL0);

            aL0 = queL0A_.DeQue<QType>();
            bL0 = queL0B_.DeQue<QType>();

            MmadParams mp;
            mp.m = BLOCK_M;
            mp.n = kvRowsAlign;
            mp.k = kAligned;
            mp.cmatrixInitVal = (kTiles == 0);
            mp.cmatrixSource  = false;
            SetWaitFlag<HardEvent::MTE1_M>();
            PipeBarrier<PIPE_M>();
            Mmad(cL0, aL0, bL0, cL0, mp);
            queL0A_.FreeTensor(aL0);
            queL0B_.FreeTensor(bL0);
        }

        queL0C_.EnQue(cL0);
        cL0 = queL0C_.DeQue<float>();

        SetWaitFlag<HardEvent::M_FIX>();

        // Fixpipe: L0C(BLOCK_M x kvRowsAlign) -> workspace_s[slot] (BLOCK_M x BLOCK_N)
        // Only kvRowsAlign columns are valid; the rest of the BLOCK_N columns are unused
        // (vec side masks them with -inf anyway via tailValid)
        FixpipeParamsV220 fixParams;
        fixParams.mSize       = BLOCK_M;
        fixParams.nSize       = kvRowsAlign;
        fixParams.srcStride   = mActAlign;
        fixParams.dstStride   = BLOCK_N;
        fixParams.ndNum       = 1;
        fixParams.srcNdStride = 0;
        fixParams.dstNdStride = 0;
        Fixpipe(sSlot, cL0, fixParams);

        queL0C_.FreeTensor(cL0);
        SetWaitFlag<HardEvent::FIX_MTE2>();
        sQueue_.ProducerReleaseFix();
    }

    // BMM2: O_tmp = P @ V  (O shape: BLOCK_M x dim)
    __aicore__ inline void ComputeMM2(int bz, int by, int t)
    {
        uint32_t dim      = tiling_.dim;
        uint32_t kvSeqLen = tiling_.kvSeqLen;
        uint32_t tailValid = tiling_.tailValid;

        auto pSlot = pQueue_.ConsumerAcquire();

        LocalTensor<QType> pL1 = pBufL1_.Get<QType>();
        LoadNdGmToNzL1(pL1, pSlot, BLOCK_M, BLOCK_N, BLOCK_N);
        SetWaitFlag<HardEvent::MTE2_MTE1>();
        pQueue_.ConsumerReleaseMte2();

        auto oSlot = oQueue_.ProducerAcquire();

        uint32_t rowStart   = t * BLOCK_N;
        uint32_t kvRows     = (tailValid != 0 && rowStart + BLOCK_N > kvSeqLen) ? tailValid : BLOCK_N;
        uint32_t kvRowsAlign = AlignUp(kvRows, C0);

        uint64_t vOffset = ((uint64_t)bz * tiling_.heads * kvSeqLen
                          + (uint64_t)by * kvSeqLen
                          + (uint64_t)rowStart) * dim;
        LocalTensor<QType> kvL1 = kvBufL1_.Get<QType>();

        uint32_t nTiles    = dim / BASE_K;
        uint32_t mActAlign = AlignUp(BLOCK_M, C0);

        for (uint32_t ni = 0; ni < nTiles; ni++) {
            SetWaitFlag<HardEvent::M_MTE1>();
            LocalTensor<QType> aL0 = queL0A_.AllocTensor<QType>();
            // P is BLOCK_M x BLOCK_N in NZ, but tail KV tiles only feed
            // kvRowsAlign columns into MMAD. Keep L0A's K layout consistent
            // with mp.k below.
            LoadNzL1ToZzL0A(aL0, pL1, BLOCK_M, kvRowsAlign, BLOCK_M);
            queL0A_.EnQue(aL0);

            // Load V slice: kvRows rows x BASE_K cols; NZ dstNzC0Stride = kvRowsAlign
            uint64_t vSliceOffset = vOffset + (uint64_t)ni * BASE_K;
            LoadNdGmToNzL1(kvL1, vGm_[vSliceOffset], kvRows, BASE_K, dim, kvRowsAlign);
            SetWaitFlag<HardEvent::MTE2_MTE1>();
            SetWaitFlag<HardEvent::M_MTE1>();
            LocalTensor<QType> bL0 = queL0B_.AllocTensor<QType>();
            // V in NZ: k=kvRowsAlign, n=BASE_K, colC0Stride=kvRowsAlign
            LoadNzL1ToZnL0B(bL0, kvL1, kvRowsAlign, BASE_K, kvRowsAlign);
            queL0B_.EnQue(bL0);

            aL0 = queL0A_.DeQue<QType>();
            bL0 = queL0B_.DeQue<QType>();

            LocalTensor<float> cL0 = queL0C_.AllocTensor<float>();
            MmadParams mp;
            mp.m = BLOCK_M;
            mp.n = BASE_K;
            mp.k = kvRowsAlign;   // actual KV rows (aligned)
            mp.cmatrixInitVal = true;
            mp.cmatrixSource  = false;
            SetWaitFlag<HardEvent::MTE1_M>();
            PipeBarrier<PIPE_M>();
            Mmad(cL0, aL0, bL0, mp);
            queL0C_.EnQue(cL0);
            cL0 = queL0C_.DeQue<float>();
            queL0A_.FreeTensor(aL0);
            queL0B_.FreeTensor(bL0);

            SetWaitFlag<HardEvent::M_FIX>();

            uint64_t wsBase = (uint64_t)ni * BASE_K;
            FixpipeParamsV220 fixParams;
            fixParams.mSize       = BLOCK_M;
            fixParams.nSize       = BASE_K;
            fixParams.srcStride   = mActAlign;
            fixParams.dstStride   = dimAlign_;
            fixParams.ndNum       = 1;
            fixParams.srcNdStride = 0;
            fixParams.dstNdStride = 0;
            Fixpipe(oSlot[wsBase], cL0, fixParams);
            SetWaitFlag<HardEvent::FIX_MTE2>();
            queL0C_.FreeTensor(cL0);
        }

        uint32_t nRemain = dim % BASE_K;
        if (nRemain > 0) {
            uint32_t nAligned = AlignUp(nRemain, C0);

            SetWaitFlag<HardEvent::M_MTE1>();
            LocalTensor<QType> aL0 = queL0A_.AllocTensor<QType>();
            LoadNzL1ToZzL0A(aL0, pL1, BLOCK_M, kvRowsAlign, BLOCK_M);
            queL0A_.EnQue(aL0);

            uint64_t vSliceOffset = vOffset + (uint64_t)nTiles * BASE_K;
            LoadNdGmToNzL1(kvL1, vGm_[vSliceOffset], kvRows, nRemain, dim, kvRowsAlign);
            SetWaitFlag<HardEvent::MTE2_MTE1>();

            SetWaitFlag<HardEvent::M_MTE1>();
            LocalTensor<QType> bL0 = queL0B_.AllocTensor<QType>();
            LoadNzL1ToZnL0B(bL0, kvL1, kvRowsAlign, nAligned, kvRowsAlign);
            queL0B_.EnQue(bL0);

            aL0 = queL0A_.DeQue<QType>();
            bL0 = queL0B_.DeQue<QType>();

            LocalTensor<float> cL0 = queL0C_.AllocTensor<float>();
            MmadParams mp;
            mp.m = BLOCK_M;
            mp.n = nAligned;
            mp.k = kvRowsAlign;
            mp.cmatrixInitVal = true;
            SetWaitFlag<HardEvent::MTE1_M>();
            PipeBarrier<PIPE_M>();
            Mmad(cL0, aL0, bL0, mp);
            queL0C_.EnQue(cL0);
            cL0 = queL0C_.DeQue<float>();
            queL0A_.FreeTensor(aL0);
            queL0B_.FreeTensor(bL0);

            SetWaitFlag<HardEvent::M_FIX>();

            uint64_t wsBase = (uint64_t)nTiles * BASE_K;
            FixpipeNzL0cToNdGm(oSlot[wsBase], cL0, nAligned, BLOCK_M);
            SetWaitFlag<HardEvent::FIX_MTE2>();
            queL0C_.FreeTensor(cL0);
        }

        SetWaitFlag<HardEvent::FIX_MTE2>();
        oQueue_.ProducerReleaseFix();
    }

private:
    FlashAttentionTiling tiling_;
    uint32_t dimAlign_;

    GlobalTensor<QType> qGm_, kGm_, vGm_;
    GlobalTensor<float> wsSGm_;
    GlobalTensor<QType> wsPGm_;
    GlobalTensor<float> wsOGm_;
    WorkspaceQueue<float, RING_SLOTS> sQueue_;
    WorkspaceQueue<QType, RING_SLOTS> pQueue_;
    WorkspaceQueue<float, RING_SLOTS> oQueue_;

    TBuf<TPosition::A1> qBufL1_;
    TBuf<TPosition::A1> kvBufL1_;
    TBuf<TPosition::A1> pBufL1_;

    TQue<TPosition::A2, 2> queL0A_;
    TQue<TPosition::B2, 2> queL0B_;
    TQue<TPosition::CO1, 1> queL0C_;
};

#endif // FLASH_ATTENTION_CUBE_H

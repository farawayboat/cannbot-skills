
#ifndef HEADER_ACLRTLAUNCH_HELLOWORLD_HKERNEL_H_
#define HEADER_ACLRTLAUNCH_HELLOWORLD_HKERNEL_H_



extern "C" uint32_t aclrtlaunch_helloworld(uint32_t numBlocks, void* stream, void* x, void* y, void* z, uint32_t totalLength);

inline uint32_t helloworld(uint32_t numBlocks, void* hold, void* stream, void* x, void* y, void* z, uint32_t totalLength)
{
    (void)hold;
    return aclrtlaunch_helloworld(numBlocks, stream, x, y, z, totalLength);
}

#endif

#ifndef HEADER_ACLRTLAUNCH_SOFTMAX_V4_HKERNEL_H_
#define HEADER_ACLRTLAUNCH_SOFTMAX_V4_HKERNEL_H_



extern "C" uint32_t aclrtlaunch_softmax_v4(uint32_t numBlocks, void* stream, void* x, void* y, int64_t totalRows, int64_t dimLength, int64_t dimLengthAlign, int64_t formerNum, int64_t formerLength, int64_t tailLength);

inline uint32_t softmax_v4(uint32_t numBlocks, void* hold, void* stream, void* x, void* y, int64_t totalRows, int64_t dimLength, int64_t dimLengthAlign, int64_t formerNum, int64_t formerLength, int64_t tailLength)
{
    (void)hold;
    return aclrtlaunch_softmax_v4(numBlocks, stream, x, y, totalRows, dimLength, dimLengthAlign, formerNum, formerLength, tailLength);
}

#endif

from easyasc.a2 import * 
import torch 

K = 4
G = 8
E_PER_G = 32
E = 256
TOPM = 16
N = 16
TOPK = 8



@func()
def process_top_experts_sum(expert_sum_scr: GMTensor, score_whole: Tensor, expert_sum_buf: DBuff, 
                        gathered_scr: Tensor, gather_idx: Tensor, sort32buf: Tensor, idx_buf: Tensor, deinterleave_idx: Tensor,
                        e1: Var, e2: Var, cnt: Var):
    valmask = Var(0, DT.uint64)
    for topm in range(TOPM):
        valmask <<= valmask * 2 + 1 
    with auto_sync():
        for e in range(e1, e2):
            gather(gathered_scr, score_whole, gather_idx, e*4, repeat=1)
            bar_v()
            sort32(sort32buf, gathered_scr, idx_buf, repeat=1)
            bar_v()
            gather(gathered_scr, sort32buf, deinterleave_idx, repeat=1)
            bar_v()
            set_mask(0, valmask)  # compute 16 sum 
            cadd(expert_sum_buf[cnt], gathered_scr, repeat=1)

            expert_sum_scr[:, e:e+1] <<= expert_sum_buf[cnt]
            cnt += 1 
    reset_mask()


@func()
def compute_top_e(expert_sum_scr: GMTensor, e_in: Tensor, top_e: Tensor, 
                  sort32_256_e: Tensor, sort128_e: Tensor, 
                  idx_buf: Tensor, deinterleave_idx: Tensor):
    e_in <<= expert_sum_scr[:, :]
    bar_all()
    sort32(sort32_256_e, e_in, idx_buf)
    bar_v()
    mergesort4(sort128_e, sort32_256_e, 32, 2)
    bar_v()
    mergesort_2seq(sort32_256_e, sort128_e, sort128_e[256], 128, 128)
    bar_v()
    gather(top_e, sort32_256_e, deinterleave_idx, 4, 1)  # gather index here 


@func()
def adjust_score(score_adj: GMTensor, score_whole: Tensor, adj_scr_out: DBuff, top_e_s32: Tensor, 
                       t1: Var, t2: Var, cnt: Var, pool_delta: Var):
    scr_var = Var(0.0)
    e_var = Var(0)
    for t in range(t1, t2):
        # adj_scr_out[cnt] <<= score_whole[t:t+1, :]
        ub_to_ub(adj_scr_out[cnt], score_whole[t:t+1, :], 1, E//8)
        bar_all()
        for n in range(N):
            e_var <<= top_e_s32[n]
            scr_var <<= score_whole[t:, e_var:]
            scr_var += 0.1 
            scr_var >>= adj_scr_out[cnt][:, e_var:]

        score_adj[t:t+1, :] <<= adj_scr_out[cnt]

        cnt += 1 

@func()
def select_valid_groups(score_adj: GMTensor, adj_scr_in: DBuff, adj_score_out: DBuff,
                        pergrp_scr: Tensor, sort32buf: Tensor, idx_buf: Tensor, 
                        t1: Var, t2: Var, cnt: Var):
    for t in range(t1, t2):
        with auto_sync():
            adj_scr_in[cnt] <<= score_adj[t:t+1, :]
            set_mask(0, 0xFFFFFFFF)  # 32 experts per group 
            cmax(pergrp_scr, adj_scr_in[cnt], repeat=G, src_rep_stride=4)
            bar_v()
            reset_mask()
            dup(adj_score_out[cnt], -99999.0)
            bar_v()
            sort32(sort32buf, pergrp_scr, idx_buf, repeat=1)
            sort32_u32 = reinterpret(sort32buf, DT.uint32)
            bar_all()
            g_idx = Var(0)
            for k in range(K):
                g_idx <<= sort32_u32[k*2+1]
                ub_to_ub(adj_score_out[cnt][g_idx*E_PER_G], adj_scr_in[cnt][g_idx*E_PER_G], 1, E_PER_G//8)
            score_adj[t:t+1, :] <<= adj_score_out[cnt]
            cnt += 1 


@kernel()
def test_moe_softbias(scr: GMTensor, biasmtx: GMTensor, score_adj: GMTensor, expert_sum_scr: GMTensor, topk_out: GMTensor, topk_out_scr: GMTensor, T: Var, pool_delta: Var):
    t_per_core = CeilDiv(T, GetVecNum())
    t1 = Var(t_per_core * GetVecIdx())
    t2 = Min(t1 + t_per_core, T)
    e_per_core = CeilDiv(E, GetVecNum())
    e1 = Var(e_per_core * GetVecIdx())
    e2 = Min(e1 + e_per_core, E)

    score_whole = Tensor(DT.float, [T, E], Position.UB)

    biasbuf = Tensor(DT.float, [1, E], Position.UB)
    marginbufff = Tensor(DT.float, [16, E], Position.UB)
    adjscrin = DBuff(DT.float, [1, E], Position.UB)
    adj_score_out = DBuff(DT.float, [1, E], Position.UB)
    # weight_out = DBuff(DT.float, [1, 64], Position.UB)

    idx_buf = Tensor(DT.uint32, [1, E], Position.UB)
    pergrp_scr = Tensor(DT.float, [1, 32], Position.UB)
    sort32buf = Tensor(DT.float, [1, 128], Position.UB)

    gather_idx = Tensor(DT.uint32, [1, 64], Position.UB)
    deinterleave_idx = Tensor(DT.uint32, [1, 64], Position.UB)

    
    expert_sum_buf = DBuff(DT.float, [1, 64], Position.UB)
    gathered_scr = Tensor(DT.float, [1, 64], Position.UB)

    e_in = Tensor(DT.float, [1, E], Position.UB)
    sort32_256_e = Tensor(DT.float, [1, E*2], Position.UB)
    sort128_e = Tensor(DT.float, [1, E*2], Position.UB)
    top_e = Tensor(DT.float, [1, 64], Position.UB)
    topk_ids = Tensor(DT.int, [1, 64], Position.UB)
    topk_scrs = Tensor(DT.float, [1, 64], Position.UB)
    ones_buf = Tensor(DT.float, [1, 64], Position.UB)
    
    # initialize buffers 
    for i in range(256):
        i >>= idx_buf[i]
    for i in range(0, 64*4*E, 4*E):
        i >>= gather_idx[i//(4*E)]
    for i in range(0, 64*8, 8):
        i >>= deinterleave_idx[i//8]
    set_mask(0, 0xFFFFFFFF) # compute 32 elements only 
    dup(pergrp_scr, -99999.0, repeat=1)
    dup(ones_buf, 1.0)
    reset_mask()
    bar_all()

    # initialize data 
    cnt = Var(0)
    score_whole <<= scr[:, :]
    biasbuf <<= biasmtx[:, :]
    bar_all()
    # compute sigmoid 
    score_whole <<= score_whole * -1.0 
    bar_v()
    score_whole <<= score_whole.exp()
    bar_v()
    score_whole <<= score_whole + 1.0 
    bar_v()
    score_whole <<= ones_buf / score_whole
    bar_v()
    # for col in unroll(4):
    #     score_whole[:, col*64:col*64+64] <<= score_whole[:, col*64:col*64+64] + biasbuf[:, col*64:col*64+64]
    # bar_v()
    # compute topm_scr.sum(dim=0)
    process_top_experts_sum(expert_sum_scr, score_whole, expert_sum_buf, gathered_scr, gather_idx, sort32buf, idx_buf, deinterleave_idx, e1, e2, cnt)
    allvec_ready()
    allvec_wait()

    # compute topm_scr_sum.topk
    compute_top_e(expert_sum_scr, e_in, top_e, sort32_256_e, sort128_e, idx_buf, deinterleave_idx)
    top_e_s32 = reinterpret(top_e, DT.uint32)

    # adjust score 
    adjust_score(score_adj, score_whole, adj_score_out, top_e_s32, t1, t2, cnt, pool_delta)
    bar_all()

    # find the topk groups and select only the valid groups 
    select_valid_groups(score_adj, adjscrin, adj_score_out, pergrp_scr, sort32buf, idx_buf, t1, t2, cnt)

    # sort along each row, and select the idx and scores 
    sum_var = Var(0.0)
    val_var = Var(0.0)
    idx_var = Var(0)
    for t in range(t1, t2):
        with auto_sync():
            adjscrin[cnt] <<= score_adj[t:t+1, :]
            sort32(sort32_256_e, adjscrin[cnt], idx_buf)
            bar_v()
            mergesort4(sort128_e, sort32_256_e, 32, 2)  # merge 4x32 -> 128 
            bar_v()
            mergesort_2seq(sort32_256_e, sort128_e, sort128_e[256], 128, 128)  # merge 2x128 -> 256 
            bar_all()
            sorted_u32 = reinterpret(sort32_256_e, DT.int)
            sum_var <<= 0.0 
            for k in range(TOPK):
                idx_var <<= sorted_u32[k*2+1]
                idx_var >>= topk_ids[k]
                # # get from adjustd (debug)
                # val_var <<= sort32_256_e[k*2] 
                # get from original value 
                val_var <<= score_whole[t:, idx_var:]
                val_var >>= topk_scrs[k]
                sum_var += val_var
            topk_ids <<= topk_ids / sum_var
            topk_out[t:t+1, :] <<= topk_ids
            topk_out_scr[t:t+1, :] <<= topk_scrs

    return score_adj, expert_sum_scr, topk_out, topk_out_scr


if __name__=='__main__':
    T = 32 
    POOL_DELTA = 0.1

    torch.manual_seed(42)

    scr_ori = torch.randn(T, E) 
    bias = torch.ones(1, E)

    # softmax of scr 
    scr = 1.0 / (1.0 + torch.exp(- scr_ori))
    # scr = scr + bias 
    
    topm_scr = torch.topk(scr, k=TOPM, dim=0)[0]
    topm_scr_sum = topm_scr.sum(dim=0, keepdim=True)
    top_e = torch.topk(topm_scr_sum[0], k=N)[1]
    score_adj = scr.clone()
    score_adj[:, top_e] += POOL_DELTA

    score_adj_grpmax = score_adj.reshape(T, G, E_PER_G).amax(-1)
    score_selected = torch.zeros(T, E) - 99999.0
    for t in unroll(T):
        sorted_idx = torch.sort(score_adj_grpmax[t], descending=True)[1]
        for k in unroll(K):
            idx = sorted_idx[k]
            score_selected[t, idx*E_PER_G: idx*E_PER_G+E_PER_G] = score_adj[t, idx*E_PER_G: idx*E_PER_G+E_PER_G]
    score_adj = score_selected

    topk_res = torch.sort(score_adj, dim=-1, stable=True, descending=True)
    topk_out = topk_res[1][:, :TOPK]
    # topk_w = topk_res[0][:, :TOPK]
    topk_w = torch.gather(scr, dim=1, index=topk_out)
    topk_out = topk_out.to(torch.int32)
    
    op = OpExec(test_moe_softbias, out_dir='./test_moe_softbias', gen_only=True, skip_compile=True, profile=False)
    score_adj_kernel, expert_sum_scr_kernel, topk_out_kernel, topk_w_kernel = op(scr_ori, bias, score_adj, topm_scr_sum, topk_out, topk_w, T, POOL_DELTA)
    
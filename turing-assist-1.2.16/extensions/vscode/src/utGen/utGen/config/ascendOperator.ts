export const ASCEND_OPERATOR_CFG: any = {
  AllGatherMatmul: {
    fields: {
      case_name: {
        type: 'string'
      },
      op_type: {
        type: 'string'
      },
      input_tensor_shape: {
        type: 'matrix'
      },
      input_tensor_range: {
        type: 'array'
      },
      input_tensor_dtype: {
        type: 'array'
      },
      bias_shape: {
        type: 'array'
      },
      world_size: {
        type: 'number'
      },
      gather_output: {
        type: 'boolean'
      },
      gather_out_shape: {
        type: 'matrix'
      },
      gather_out_dtype: {
        type: 'string'
      },
      output_shape: {
        type: 'array'
      },
      output_dtype: {
        type: 'string'
      },
      is_trans_a: {
        type: 'boolean'
      },
      is_trans_b: {
        type: 'boolean'
      },
      gather_index: {
        type: 'number'
      },
      comm_turn: {
        type: 'number'
      },
      soc_version: {
        type: 'string'
      },
      tiling_key: {
        type: 'string'
      },
    },
  },
  MatmulReduceScatter: {
    fields: {
      case_name: {
        type: 'string'
      },
      op_type: {
        type: 'string'
      },
      input_tensor_shape: {
        type: 'matrix'
      },
      input_tensor_range: {
        type: 'array'
      },
      input_tensor_dtype: {
        type: 'array'
      },
      bias_shape: {
        type: 'array'
      },
      world_size: {
        type: 'number'
      },
      reduce_op: {
        type: 'string'
      },
      output_shape: {
        type: 'array'
      },
      output_dtype: {
        type: 'string'
      },
      is_trans_a: {
        type: 'boolean'
      },
      is_trans_b: {
        type: 'boolean'
      },
      comm_turn: {
        type: 'number'
      },
      soc_version: {
        type: 'string'
      },
      tiling_key: {
        type: 'string'
      },
    },
  },
  MatmulAllReduce: {
    fields: {
      case_name: {
        type: 'string'
      },
      op_type: {
        type: 'string'
      },
      input_tensor_shape: {
        type: 'matrix'
      },
      input_tensor_range: {
        type: 'array'
      },
      input_tensor_dtype: {
        type: 'array'
      },
      bias_shape: {
        type: 'array'
      },
      world_size: {
        type: 'number'
      },
      reduce_op: {
        type: 'string'
      },
      output_shape: {
        type: 'array'
      },
      output_dtype: {
        type: 'string'
      },
      is_trans_a: {
        type: 'boolean'
      },
      is_trans_b: {
        type: 'boolean'
      },
      comm_turn: {
        type: 'number'
      },
      soc_version: {
        type: 'string'
      },
      tiling_key: {
        type: 'string'
      },
    }
  },
  MatmulReduceScatterV2: {
    fields: {
      case_name: {
        type: 'string'
      },
      op_type: {
        type: 'string'
      },
      input_tensor_shape: {
        type: 'matrix'
      },
      tensor_scale_shape: {
        type: 'matrix'
      },
      output_shape: {
        type: 'array'
      },
      reduce_op: {
        type: 'string'
      },
      is_trans_a: {
        type: 'boolean'
      },
      is_trans_b: {
        type: 'boolean'
      },
      comm_turn: {
        type: 'number'
      },
      rank_size: {
        type: 'number'
      },
      block_size: {
        type: 'number'
      },
      block_axis: {
        type: 'number'
      },
      is_amax_out: {
        type: 'boolean'
      },
      y_dtype: {
        type: 'number'
      },
      input_tensor_dtype_v2: {
        type: 'array'
      },
      output_tensor_dtype_v2: {
        type: 'array'
      },
      tiling_key: {
        type: 'string'
      }
    }
  },
  FlashAttentionScore: {
    fields: {
      CaseName: {
        type: 'string'
      },
      Enable: {
        type: 'boolean'
      },
      DebugInfo: {
        type: 'string'
      },
      RunTiling: {
        type: 'boolean'
      },
      RunKernel: {
        type: 'boolean'
      },
      ExpectSuccess: {
        type: 'boolean'
      },
      ExpectTilingKey: {
        type: 'string'
      },
      ExpectTilingBlockDim: {
        type: 'string'
      },
      B: {
        type: 'number'
      },
      N2: {
        type: 'number'
      },
      G: {
        type: 'number'
      },
      S1: {
        type: 'number'
      },
      S2: {
        type: 'number'
      },
      D: {
        type: 'number'
      },
      Dtype: {
        type: 'string'
      },
      Layout: {
        type: 'string'
      },
      Scale: {
        type: 'string'
      },
      KeepProb: {
        type: 'string'
      },
      PreTokens: {
        type: 'number'
      },
      NxtTokens: {
        type: 'number'
      },
      InnerPrecise: {
        type: 'number'
      },
      SparseMode: {
        type: 'number'
      },
      PseShapeType: {
        type: 'string'
      },
      DropMaskShapeType: {
        type: 'string'
      },
      PaddingMaskShapeType: {
        type: 'string'
      },
      AttentionMaskShapeType: {
        type: 'string'
      },
      AttentionMaskDtype: {
        type: 'string'
      },
      PrefixShapeType: {
        type: 'string'
      },
      PrefixTensorData: {
        'type': 'string'
      },
      ActualSeqQTensorData: {
        'type': 'string'
      },
      ActualSeqKVTensorData: {
        'type': 'string'
      }
    }
  },
  FlashAttentionScoreGrad: {
    fields: {
      CaseName: {
        type: 'string'
      },
      Enable: {
        type: 'boolean'
      },
      DebugInfo: {
        type: 'string'
      },
      RunTiling: {
        type: 'boolean'
      },
      RunKernel: {
        type: 'boolean'
      },
      Deterministic: {
        type: 'boolean'
      },
      ExpectSuccess: {
        type: 'boolean'
      },
      ExpectTilingKey: {
        type: 'string'
      },
      ExpectTilingBlockDim: {
        type: 'string'
      },
      B: {
        type: 'number'
      },
      N2: {
        type: 'number'
      },
      G: {
        type: 'number'
      },
      S1: {
        type: 'number'
      },
      S2: {
        type: 'number'
      },
      D: {
        type: 'number'
      },
      Dtype: {
        type: 'string'
      },
      Layout: {
        type: 'string'
      },
      Scale: {
        type: 'string'
      },
      KeepProb: {
        type: 'string'
      },
      PreTokens: {
        type: 'number'
      },
      NxtTokens: {
        type: 'number'
      },
      InnerPrecise: {
        type: 'number'
      },
      SparseMode: {
        type: 'number'
      },
      PseShapeType: {
        type: 'string'
      },
      DropMaskShapeType: {
        type: 'string'
      },
      PaddingMaskShapeType: {
        type: 'string'
      },
      AttentionMaskShapeType: {
        type: 'string'
      },
      AttentionMaskDtype: {
        type: 'string'
      },
      PrefixShapeType: {
        type: 'string'
      },
      TilingTemplatePriority: {
        type: 'string'
      }
    }
  }
}

export const GEN_COUNT_PER_GROUP = 5;
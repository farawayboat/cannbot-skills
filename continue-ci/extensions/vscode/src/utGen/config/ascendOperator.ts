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
  }
}

export const GEN_COUNT_PER_GROUP = 5;
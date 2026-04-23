#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Conv3d 系列算子形状计算工具

支持的算子：
- Conv3d: 正向卷积
- Conv3dBackpropFilter: 权重梯度
- Conv3dBackpropInput: 输入梯度
- Conv3DTranspose: 转置卷积

用法:
    python conv3d_shape_calculator.py --op conv3d --input 1,16,32,224,224 --filter 64,16,3,3,3 --stride 1,1,1,2,2 --pad 1,1,1,1,1,1
"""

import argparse
import math
from typing import List, Tuple, Optional


def parse_shape(s: str) -> List[int]:
    """解析形状字符串"""
    return [int(x) for x in s.split(',')]


def format_shape(shape: List[int]) -> str:
    """格式化形状为字符串"""
    return '{' + ', '.join(str(x) for x in shape) + '}'


class Conv3dShapeCalculator:
    """Conv3d 系列算子形状计算器"""
    
    @staticmethod
    def calc_conv3d_output(
        input_shape: List[int],
        filter_shape: List[int],
        strides: List[int],
        pads: List[int],
        dilations: List[int],
        groups: int = 1
    ) -> Tuple[List[int], dict]:
        """
        计算 Conv3d 正向输出形状
        
        公式:
            Dout = floor((Din + padD0 + padD1 - dilationD*(KD-1) - 1) / strideD + 1)
            Hout = floor((Hin + padH0 + padH1 - dilationH*(KH-1) - 1) / strideH + 1)
            Wout = floor((Win + padW0 + padW1 - dilationW*(KW-1) - 1) / strideW + 1)
        
        Args:
            input_shape: {N, Cin, Din, Hin, Win}
            filter_shape: {Cout, Cin/groups, KD, KH, KW}
            strides: {sN, sC, sD, sH, sW}
            pads: {padD0, padD1, padH0, padH1, padW0, padW1}
            dilations: {dN, dC, dD, dH, dW}
            groups: 分组数
        
        Returns:
            output_shape: {N, Cout, Dout, Hout, Wout}
            info: 详细计算信息
        """
        N, Cin, Din, Hin, Win = input_shape
        Cout, Cin_per_group, KD, KH, KW = filter_shape
        _, _, sD, sH, sW = strides
        padD0, padD1, padH0, padH1, padW0, padW1 = pads
        _, _, dD, dH, dW = dilations
        
        # 验证 Cin
        if Cin_per_group * groups != Cin:
            raise ValueError(f"filter Cin/groups ({Cin_per_group}) * groups ({groups}) != input Cin ({Cin})")
        
        # 计算输出形状
        Dout = math.floor((Din + padD0 + padD1 - dD * (KD - 1) - 1) / sD + 1)
        Hout = math.floor((Hin + padH0 + padH1 - dH * (KH - 1) - 1) / sH + 1)
        Wout = math.floor((Win + padW0 + padW1 - dW * (KW - 1) - 1) / sW + 1)
        
        output_shape = [N, Cout, Dout, Hout, Wout]
        
        info = {
            'input_shape': format_shape(input_shape),
            'filter_shape': format_shape(filter_shape),
            'output_shape': format_shape(output_shape),
            'calculation': {
                'Dout': f'floor(({Din} + {padD0} + {padD1} - {dD}*({KD}-1) - 1) / {sD} + 1) = {Dout}',
                'Hout': f'floor(({Hin} + {padH0} + {padH1} - {dH}*({KH}-1) - 1) / {sH} + 1) = {Hout}',
                'Wout': f'floor(({Win} + {padW0} + {padW1} - {dW}*({KW}-1) - 1) / {sW} + 1) = {Wout}',
            }
        }
        
        return output_shape, info
    
    @staticmethod
    def calc_backprop_filter_shapes(
        fmap_shape: List[int],
        filter_shape: List[int],
        out_backprop_shape: List[int],
        strides: List[int],
        pads: List[int],
        dilations: List[int],
        groups: int = 1
    ) -> dict:
        """
        验证 Conv3dBackpropFilter 形状关系
        
        Args:
            fmap_shape: {N, Cin, Din, Hin, Win} 输入特征图
            filter_shape: {Cout, Cin/groups, KD, KH, KW} 权重
            out_backprop_shape: {N, Cout, Dout, Hout, Wout} 输出梯度
        
        Returns:
            验证结果和详细计算信息
        """
        N, Cin, Din, Hin, Win = fmap_shape
        Cout, Cin_per_group, KD, KH, KW = filter_shape
        N_out, Cout_out, Dout, Hout, Wout = out_backprop_shape
        _, _, sD, sH, sW = strides
        padD0, padD1, padH0, padH1, padW0, padW1 = pads
        _, _, dD, dH, dW = dilations
        
        errors = []
        warnings = []
        
        # 验证 N
        if N != N_out:
            errors.append(f"N 不匹配: fmap N={N}, out_backprop N={N_out}")
        
        # 验证 Cout
        if Cout != Cout_out:
            errors.append(f"Cout 不匹配: filter Cout={Cout}, out_backprop Cout={Cout_out}")
        
        # 验证 Cin/groups
        expected_cin_per_group = Cin // groups
        if Cin_per_group != expected_cin_per_group:
            errors.append(f"filter Cin/groups 错误: 期望 {expected_cin_per_group}, 实际 {Cin_per_group}")
        
        # 验证正向卷积输出形状关系
        # 正向: out_backprop 是正向卷积的输出
        # 所以应该满足: Dout = floor((Din + padD - dilationD*(KD-1) - 1) / strideD + 1)
        expected_Dout = math.floor((Din + padD0 + padD1 - dD * (KD - 1) - 1) / sD + 1)
        expected_Hout = math.floor((Hin + padH0 + padH1 - dH * (KH - 1) - 1) / sH + 1)
        expected_Wout = math.floor((Win + padW0 + padW1 - dW * (KW - 1) - 1) / sW + 1)
        
        if Dout != expected_Dout:
            warnings.append(f"Dout 可能不匹配: 实际={Dout}, 根据公式计算={expected_Dout}")
        if Hout != expected_Hout:
            warnings.append(f"Hout 可能不匹配: 实际={Hout}, 根据公式计算={expected_Hout}")
        if Wout != expected_Wout:
            warnings.append(f"Wout 可能不匹配: 实际={Wout}, 根据公式计算={expected_Wout}")
        
        return {
            'valid': len(errors) == 0,
            'errors': errors,
            'warnings': warnings,
            'shapes': {
                'fmap': format_shape(fmap_shape),
                'filter': format_shape(filter_shape),
                'out_backprop': format_shape(out_backprop_shape),
            },
            'expected_output': format_shape([N, Cout, expected_Dout, expected_Hout, expected_Wout]),
        }
    
    @staticmethod
    def calc_backprop_input_shapes(
        input_size: List[int],
        filter_shape: List[int],
        out_backprop_shape: List[int],
        strides: List[int],
        pads: List[int],
        dilations: List[int],
        groups: int = 1
    ) -> dict:
        """
        验证 Conv3dBackpropInput 形状关系
        
        Args:
            input_size: {N, Cin, Din, Hin, Win} 输出形状描述(y的形状)
            filter_shape: {Cout, Cin/groups, KD, KH, KW}
            out_backprop_shape: {N, Cout, Dout, Hout, Wout} 输出梯度
        
        Returns:
            验证结果和详细计算信息
        """
        N, Cin, Din, Hin, Win = input_size
        Cout, Cin_per_group, KD, KH, KW = filter_shape
        N_out, Cout_out, Dout, Hout, Wout = out_backprop_shape
        _, _, sD, sH, sW = strides
        padD0, padD1, padH0, padH1, padW0, padW1 = pads
        _, _, dD, dH, dW = dilations
        
        errors = []
        warnings = []
        
        # 验证 N
        if N != N_out:
            errors.append(f"N 不匹配: input_size N={N}, out_backprop N={N_out}")
        
        # 验证 Cout
        if Cout != Cout_out:
            errors.append(f"Cout 不匹配: filter Cout={Cout}, out_backprop Cout={Cout_out}")
        
        # 验证 Cin/groups
        expected_cin_per_group = Cin // groups
        if Cin_per_group != expected_cin_per_group:
            errors.append(f"filter Cin/groups 错误: 期望 {expected_cin_per_group}, 实际 {Cin_per_group}")
        
        # 验证正向卷积输出形状关系
        # y 是输入梯度，形状与正向卷积输入相同
        # out_backprop 是正向卷积输出
        expected_Dout = math.floor((Din + padD0 + padD1 - dD * (KD - 1) - 1) / sD + 1)
        expected_Hout = math.floor((Hin + padH0 + padH1 - dH * (KH - 1) - 1) / sH + 1)
        expected_Wout = math.floor((Win + padW0 + padW1 - dW * (KW - 1) - 1) / sW + 1)
        
        if Dout != expected_Dout:
            warnings.append(f"Dout 可能不匹配: 实际={Dout}, 根据公式计算={expected_Dout}")
        if Hout != expected_Hout:
            warnings.append(f"Hout 可能不匹配: 实际={Hout}, 根据公式计算={expected_Hout}")
        if Wout != expected_Wout:
            warnings.append(f"Wout 可能不匹配: 实际={Wout}, 根据公式计算={expected_Wout}")
        
        return {
            'valid': len(errors) == 0,
            'errors': errors,
            'warnings': warnings,
            'shapes': {
                'input_size (y)': format_shape(input_size),
                'filter': format_shape(filter_shape),
                'out_backprop': format_shape(out_backprop_shape),
            },
            'expected_out_backprop': format_shape([N, Cout, expected_Dout, expected_Hout, expected_Wout]),
        }
    
    @staticmethod
    def calc_transpose_shapes(
        input_size: List[int],
        x_shape: List[int],
        filter_shape: List[int],
        strides: List[int],
        pads: List[int],
        dilations: List[int],
        output_padding: List[int],
        groups: int = 1
    ) -> dict:
        """
        计算和验证 Conv3DTranspose 形状关系
        
        公式:
            Dout = (Din - 1) * strideD - 2*padD + dilationD*(KD-1) + output_paddingD + 1
            Hout = (Hin - 1) * strideH - 2*padH + dilationH*(KH-1) + output_paddingH + 1
            Wout = (Win - 1) * strideW - 2*padW + dilationW*(KW-1) + output_paddingW + 1
        
        Args:
            input_size: {N, Cout, Dout, Hout, Wout} 输出形状描述
            x_shape: {N, Cin, Din, Hin, Win} 输入
            filter_shape: {Cin, Cin/groups, KD, KH, KW}
            output_padding: {oD, oH, oW, ...} 输出填充
        
        Returns:
            验证结果和详细计算信息
        """
        N_y, Cout_y, Dout_expected, Hout_expected, Wout_expected = input_size
        N, Cin, Din, Hin, Win = x_shape
        Cin_filter, Cin_per_group, KD, KH, KW = filter_shape
        _, _, sD, sH, sW = strides
        padD0, padD1, padH0, padH1, padW0, padW1 = pads
        _, _, dD, dH, dW = dilations
        
        # output_padding 通常是 5 维
        oD = output_padding[2] if len(output_padding) > 2 else 0
        oH = output_padding[3] if len(output_padding) > 3 else 0
        oW = output_padding[4] if len(output_padding) > 4 else 0
        
        errors = []
        warnings = []
        
        # 验证 N
        if N != N_y:
            errors.append(f"N 不匹配: x N={N}, input_size N={N_y}")
        
        # 验证 Cin 关系
        if Cin != Cin_filter:
            errors.append(f"filter Cin 与 x Cin 不匹配: filter={Cin_filter}, x={Cin}")
        
        # 验证 Cin/groups
        expected_cin_per_group = Cin // groups
        if Cin_per_group != expected_cin_per_group:
            errors.append(f"filter Cin/groups 错误: 期望 {expected_cin_per_group}, 实际 {Cin_per_group}")
        
        # 计算预期输出形状
        # Dout = (Din - 1) * strideD - 2*padD + dilationD*(KD-1) + output_paddingD + 1
        calc_Dout = (Din - 1) * sD - (padD0 + padD1) + dD * (KD - 1) + oD + 1
        calc_Hout = (Hin - 1) * sH - (padH0 + padH1) + dH * (KH - 1) + oH + 1
        calc_Wout = (Win - 1) * sW - (padW0 + padW1) + dW * (KW - 1) + oW + 1
        
        if Dout_expected != calc_Dout:
            warnings.append(f"Dout 不匹配: input_size={Dout_expected}, 根据公式计算={calc_Dout}")
        if Hout_expected != calc_Hout:
            warnings.append(f"Hout 不匹配: input_size={Hout_expected}, 根据公式计算={calc_Hout}")
        if Wout_expected != calc_Wout:
            warnings.append(f"Wout 不匹配: input_size={Wout_expected}, 根据公式计算={calc_Wout}")
        
        return {
            'valid': len(errors) == 0,
            'errors': errors,
            'warnings': warnings,
            'shapes': {
                'input_size (y)': format_shape(input_size),
                'x': format_shape(x_shape),
                'filter': format_shape(filter_shape),
            },
            'calculation': {
                'Dout': f'({Din} - 1) * {sD} - ({padD0}+{padD1}) + {dD}*({KD}-1) + {oD} + 1 = {calc_Dout}',
                'Hout': f'({Hin} - 1) * {sH} - ({padH0}+{padH1}) + {dH}*({KH}-1) + {oH} + 1 = {calc_Hout}',
                'Wout': f'({Win} - 1) * {sW} - ({padW0}+{padW1}) + {dW}*({KW}-1) + {oW} + 1 = {calc_Wout}',
            },
            'calculated_y': format_shape([N, Cin, calc_Dout, calc_Hout, calc_Wout]),
        }
    
    @staticmethod
    def calc_backprop_input_from_forward(
        fmap_shape: List[int],
        filter_shape: List[int],
        strides: List[int],
        pads: List[int],
        dilations: List[int],
        groups: int = 1
    ) -> dict:
        """
        从正向卷积参数计算 Conv3dBackpropInput 的所有形状
        
        给定正向卷积的 fmap 和 filter，计算 out_backprop 和 y 的形状
        """
        N, Cin, Din, Hin, Win = fmap_shape
        Cout, Cin_per_group, KD, KH, KW = filter_shape
        _, _, sD, sH, sW = strides
        padD0, padD1, padH0, padH1, padW0, padW1 = pads
        _, _, dD, dH, dW = dilations
        
        # 计算 out_backprop 形状（正向卷积输出）
        Dout = math.floor((Din + padD0 + padD1 - dD * (KD - 1) - 1) / sD + 1)
        Hout = math.floor((Hin + padH0 + padH1 - dH * (KH - 1) - 1) / sH + 1)
        Wout = math.floor((Win + padW0 + padW1 - dW * (KW - 1) - 1) / sW + 1)
        
        return {
            'input_size (y)': format_shape(fmap_shape),  # y 形状与 fmap 相同
            'filter': format_shape(filter_shape),
            'out_backprop': format_shape([N, Cout, Dout, Hout, Wout]),
            'calculation': {
                '正向卷积输出 (out_backprop)': {
                    'Dout': f'floor(({Din} + {padD0} + {padD1} - {dD}*({KD}-1) - 1) / {sD} + 1) = {Dout}',
                    'Hout': f'floor(({Hin} + {padH0} + {padH1} - {dH}*({KH}-1) - 1) / {sH} + 1) = {Hout}',
                    'Wout': f'floor(({Win} + {padW0} + {padW1} - {dW}*({KW}-1) - 1) / {sW} + 1) = {Wout}',
                }
            }
        }


def main():
    parser = argparse.ArgumentParser(
        description='Conv3d 系列算子形状计算工具',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog='''
示例:
  # 计算 Conv3d 正向输出
  python conv3d_shape_calculator.py --op conv3d --input 1,16,32,224,224 --filter 64,16,3,3,3 --stride 1,1,1,2,2 --pad 1,1,1,1,1,1

  # 验证 Conv3dBackpropFilter 形状
  python conv3d_shape_calculator.py --op backprop_filter --fmap 1,16,32,224,224 --filter 64,16,3,3,3 --out-backprop 1,64,32,112,112 --stride 1,1,1,2,2 --pad 1,1,1,1,1,1

  # 验证 Conv3dBackpropInput 形状
  python conv3d_shape_calculator.py --op backprop_input --input-size 1,16,32,224,224 --filter 64,16,3,3,3 --out-backprop 1,64,32,112,112 --stride 1,1,1,2,2 --pad 1,1,1,1,1,1

  # 计算 Conv3DTranspose 形状
  python conv3d_shape_calculator.py --op transpose --input-size 1,2,5,5,5 --x 1,2,1,4,4 --filter 2,2,5,2,2 --stride 1,1,1,1,1 --pad 0,0,0,0,0,0 --output-padding 0,0,0,0,0

  # 从正向卷积计算 backprop_input 参数
  python conv3d_shape_calculator.py --op backprop_input_gen --fmap 1,16,32,224,224 --filter 64,16,3,3,3 --stride 1,1,1,2,2 --pad 1,1,1,1,1,1
        '''
    )
    
    parser.add_argument('--op', type=str, required=True,
                       choices=['conv3d', 'backprop_filter', 'backprop_input', 'transpose', 'backprop_input_gen'],
                       help='算子类型')
    
    # 通用参数
    parser.add_argument('--stride', type=str, default='1,1,1,1,1',
                       help='strides: {sN, sC, sD, sH, sW}')
    parser.add_argument('--pad', type=str, default='0,0,0,0,0,0',
                       help='pads: {padD0, padD1, padH0, padH1, padW0, padW1}')
    parser.add_argument('--dilation', type=str, default='1,1,1,1,1',
                       help='dilations: {dN, dC, dD, dH, dW}')
    parser.add_argument('--groups', type=int, default=1,
                       help='groups 数量')
    
    # Conv3d / backprop_input_gen 参数
    parser.add_argument('--input', type=str,
                       help='输入形状: {N, Cin, Din, Hin, Win} (用于 conv3d)')
    parser.add_argument('--filter', type=str, required=True,
                       help='filter形状: {Cout, Cin/groups, KD, KH, KW}')
    
    # BackpropFilter 参数
    parser.add_argument('--fmap', type=str,
                       help='fmap形状: {N, Cin, Din, Hin, Win}')
    parser.add_argument('--out-backprop', type=str,
                       help='out_backprop形状: {N, Cout, Dout, Hout, Wout}')
    
    # BackpropInput / Transpose 参数
    parser.add_argument('--input-size', type=str,
                       help='input_size形状 (用于 backprop_input 和 transpose)')
    
    # Transpose 参数
    parser.add_argument('--x', type=str,
                       help='x形状 (用于 transpose): {N, Cin, Din, Hin, Win}')
    parser.add_argument('--output-padding', type=str, default='0,0,0,0,0',
                       help='output_padding (transpose特有)')
    
    args = parser.parse_args()
    
    calc = Conv3dShapeCalculator()
    
    strides = parse_shape(args.stride)
    pads = parse_shape(args.pad)
    dilations = parse_shape(args.dilation)
    filter_shape = parse_shape(args.filter)
    
    print(f"\n{'='*60}")
    print(f"算子类型: {args.op}")
    print(f"{'='*60}\n")
    
    if args.op == 'conv3d':
        if not args.input:
            print("错误: conv3d 需要 --input 参数")
            return
        input_shape = parse_shape(args.input)
        output_shape, info = calc.calc_conv3d_output(
            input_shape, filter_shape, strides, pads, dilations, args.groups
        )
        print(f"输入形状:   {info['input_shape']}")
        print(f"Filter形状: {info['filter_shape']}")
        print(f"输出形状:   {info['output_shape']}")
        print(f"\n计算过程:")
        for k, v in info['calculation'].items():
            print(f"  {k}: {v}")
    
    elif args.op == 'backprop_filter':
        if not args.fmap or not args.out_backprop:
            print("错误: backprop_filter 需要 --fmap 和 --out-backprop 参数")
            return
        fmap_shape = parse_shape(args.fmap)
        out_backprop_shape = parse_shape(args.out_backprop)
        result = calc.calc_backprop_filter_shapes(
            fmap_shape, filter_shape, out_backprop_shape,
            strides, pads, dilations, args.groups
        )
        print(f"fmap形状:        {result['shapes']['fmap']}")
        print(f"filter形状:      {result['shapes']['filter']}")
        print(f"out_backprop形状: {result['shapes']['out_backprop']}")
        print(f"\n预期 out_backprop: {result['expected_output']}")
        if result['errors']:
            print(f"\n错误:")
            for e in result['errors']:
                print(f"  ❌ {e}")
        if result['warnings']:
            print(f"\n警告:")
            for w in result['warnings']:
                print(f"  ⚠️  {w}")
        print(f"\n验证结果: {'✅ 通过' if result['valid'] else '❌ 失败'}")
    
    elif args.op == 'backprop_input':
        if not args.input_size or not args.out_backprop:
            print("错误: backprop_input 需要 --input-size 和 --out-backprop 参数")
            return
        input_size = parse_shape(args.input_size)
        out_backprop_shape = parse_shape(args.out_backprop)
        result = calc.calc_backprop_input_shapes(
            input_size, filter_shape, out_backprop_shape,
            strides, pads, dilations, args.groups
        )
        print(f"input_size (y):  {result['shapes']['input_size (y)']}")
        print(f"filter形状:      {result['shapes']['filter']}")
        print(f"out_backprop形状: {result['shapes']['out_backprop']}")
        print(f"\n预期 out_backprop: {result['expected_out_backprop']}")
        if result['errors']:
            print(f"\n错误:")
            for e in result['errors']:
                print(f"  ❌ {e}")
        if result['warnings']:
            print(f"\n警告:")
            for w in result['warnings']:
                print(f"  ⚠️  {w}")
        print(f"\n验证结果: {'✅ 通过' if result['valid'] else '❌ 失败'}")
    
    elif args.op == 'backprop_input_gen':
        if not args.fmap:
            print("错误: backprop_input_gen 需要 --fmap 参数")
            return
        fmap_shape = parse_shape(args.fmap)
        result = calc.calc_backprop_input_from_forward(
            fmap_shape, filter_shape, strides, pads, dilations, args.groups
        )
        print("从正向卷积参数生成 Conv3dBackpropInput 形状:\n")
        print(f"input_size (y):  {result['input_size (y)']}")
        print(f"filter形状:      {result['filter']}")
        print(f"out_backprop形状: {result['out_backprop']}")
        print(f"\n计算过程:")
        for k, v in result['calculation']['正向卷积输出 (out_backprop)'].items():
            print(f"  {k}: {v}")
    
    elif args.op == 'transpose':
        if not args.input_size or not args.x:
            print("错误: transpose 需要 --input-size 和 --x 参数")
            return
        input_size = parse_shape(args.input_size)
        x_shape = parse_shape(args.x)
        output_padding = parse_shape(args.output_padding)
        result = calc.calc_transpose_shapes(
            input_size, x_shape, filter_shape,
            strides, pads, dilations, output_padding, args.groups
        )
        print(f"input_size (y): {result['shapes']['input_size (y)']}")
        print(f"x形状:          {result['shapes']['x']}")
        print(f"filter形状:     {result['shapes']['filter']}")
        print(f"\n计算过程:")
        for k, v in result['calculation'].items():
            print(f"  {k}: {v}")
        print(f"\n计算得到 y: {result['calculated_y']}")
        if result['errors']:
            print(f"\n错误:")
            for e in result['errors']:
                print(f"  ❌ {e}")
        if result['warnings']:
            print(f"\n警告:")
            for w in result['warnings']:
                print(f"  ⚠️  {w}")
        print(f"\n验证结果: {'✅ 通过' if result['valid'] else '❌ 失败'}")


if __name__ == '__main__':
    main()
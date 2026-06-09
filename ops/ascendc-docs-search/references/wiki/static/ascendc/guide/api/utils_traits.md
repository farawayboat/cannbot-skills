---
title: AscendC Utils 类型判断与修饰Traits API
ID: wiki_static_ascendc_guide_api_utils_traits
tags: [ascendc, api, utils, traits, is_convertible, is_same]
sources: ["raw/static/ascendc/asc-devkit/docs/api/README.md"]
created: 2026-06-03
updated: 2026-06-03
---

# AscendC Utils 类型判断与修饰Traits API

C++标准库类型Traits在编译期判断类型属性、修改类型限定符，为模板编程提供类型约束与分支选择能力。

## 类型判断Traits

| 接口 | 功能 |
|------|------|
| is_convertible | 判断两个类型间是否可隐式转换 |
| is_base_of | 判断一个类型是否为另一个的基类 |
| is_same | 判断两个类型是否完全相同 |
| is_void | 判断是否为void类型 |
| is_integral | 判断是否为整数类型 |
| is_floating_point | 判断是否为浮点类型 |
| is_array | 判断是否为数组类型 |
| is_pointer | 判断是否为指针类型 |
| is_reference | 判断是否为引用类型 |
| is_const | 判断是否为const限定类型 |

## 类型修饰Traits

| 接口 | 功能 |
|------|------|
| remove_const / add_const | 移除/添加const限定符 |
| remove_volatile / add_volatile | 移除/添加volatile限定符 |
| remove_cv / add_cv | 移除/添加const和volatile限定符 |
| remove_reference | 移除引用限定符 |
| add_lvalue_reference / add_rvalue_reference | 添加左值/右值引用限定符 |
| remove_pointer / add_pointer | 移除/添加指针限定符 |
| enable_if | 条件启用/禁用模板 |
| conditional | 根据布尔条件从两个类型中选择 |
| integral_constant | 封装编译时常量整数值 |

参考文档
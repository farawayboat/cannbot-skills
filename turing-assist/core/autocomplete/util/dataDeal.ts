// processTokenData.ts

export interface TokenData {
  probabilities: number;
  token: string;
  text_offset: number;
}

export interface TokenProcessingResult {
  minProbability: number;
  minToken: string;
  minTextOffset: number;
  averageProbability: number;
}

/**
 * 处理字符串和token对象数组，返回包含四个关键值的对象
 * @param inputString - 原始字符串
 * @param tokenData - token对象数组
 * @returns 包含四个关键值的对象
 */
export function processTokenData(
  inputString: string,
  tokenData: TokenData[]
): TokenProcessingResult {
  // 1. 筛选出token属性被字符串包括的对象
  const filteredObjects = tokenData.filter(item => {
    // 处理token字符串，移除可能的空格前缀，确保准确匹配
    const token = item.token.trim();
    // 检查token是否在输入字符串中
    return inputString.includes(token);
  });
  // 如果筛选后没有对象，返回默认对象
  if (filteredObjects.length === 0) {
    console.warn("警告：没有找到被字符串包括的token对象");
    return {
      minProbability: 0,
      minToken: "",
      minTextOffset: 0,
      averageProbability: 0
    };
  }

  // 2. 找到probabilities最小的对象
  let minProbObject = filteredObjects[0];
  for (let i = 1; i < filteredObjects.length; i++) {
    if (filteredObjects[i].probabilities < minProbObject.probabilities) {
      minProbObject = filteredObjects[i];
    }
  }

  // 3. 计算对象数组的probabilities平均值（保留6位小数）
  const totalProb = filteredObjects.reduce((sum, item) => sum + item.probabilities, 0);
  const averageProb = parseFloat((totalProb / filteredObjects.length).toFixed(6));

  // 4. 返回结果对象
  return {
    averageProbability: averageProb,
    minProbability: minProbObject.probabilities,
    minToken: minProbObject.token,
    minTextOffset: minProbObject.text_offset
  };
}

/**
 * 可选：也提供一个返回数组版本的函数
 * @param inputString - 原始字符串
 * @param tokenData - token对象数组
 * @returns 包含四个值的数组：[最小probability值, 对应token, 对应text_offset, 平均probability值]
 */
export function processTokenDataAsArray(
  inputString: string,
  tokenData: TokenData[]
): [number, string, number, number] {
  const result = processTokenData(inputString, tokenData);
  return [
    result.minProbability,
    result.minToken,
    result.minTextOffset,
    result.averageProbability
  ];
}

// 默认导出主函数（返回对象版本）
export default processTokenData;
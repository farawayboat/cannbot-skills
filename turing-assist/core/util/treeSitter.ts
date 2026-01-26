// tree-sitter-parser.ts
import fs from "node:fs";
import path from "path";

import Parser, { Language } from "web-tree-sitter";
import { FileSymbolMap, IDE, SymbolWithRange } from "..";
import { getUriFileExtension } from "./uri";

export enum LanguageName {
  CPP = "cpp",
  C_SHARP = "c_sharp",
  C = "c",
  CSS = "css",
  PHP = "php",
  BASH = "bash",
  JSON = "json",
  TYPESCRIPT = "typescript",
  TSX = "tsx",
  ELM = "elm",
  JAVASCRIPT = "javascript",
  PYTHON = "python",
  ELISP = "elisp",
  ELIXIR = "elixir",
  GO = "go",
  EMBEDDED_TEMPLATE = "embedded_template",
  HTML = "html",
  JAVA = "java",
  LUA = "lua",
  OCAML = "ocaml",
  QL = "ql",
  RESCRIPT = "rescript",
  RUBY = "ruby",
  RUST = "rust",
  SYSTEMRDL = "systemrdl",
  TOML = "toml",
  SOLIDITY = "solidity",
}

export const supportedLanguages: { [key: string]: LanguageName } = {
  cpp: LanguageName.CPP,
  hpp: LanguageName.CPP,
  cc: LanguageName.CPP,
  cxx: LanguageName.CPP,
  hxx: LanguageName.CPP,
  cp: LanguageName.CPP,
  hh: LanguageName.CPP,
  inc: LanguageName.CPP,
  cs: LanguageName.C_SHARP,
  c: LanguageName.C,
  h: LanguageName.C,
  css: LanguageName.CSS,
  php: LanguageName.PHP,
  phtml: LanguageName.PHP,
  php3: LanguageName.PHP,
  php4: LanguageName.PHP,
  php5: LanguageName.PHP,
  php7: LanguageName.PHP,
  phps: LanguageName.PHP,
  "php-s": LanguageName.PHP,
  bash: LanguageName.BASH,
  sh: LanguageName.BASH,
  json: LanguageName.JSON,
  ts: LanguageName.TYPESCRIPT,
  mts: LanguageName.TYPESCRIPT,
  cts: LanguageName.TYPESCRIPT,
  tsx: LanguageName.TSX,
  elm: LanguageName.ELM,
  js: LanguageName.JAVASCRIPT,
  jsx: LanguageName.JAVASCRIPT,
  mjs: LanguageName.JAVASCRIPT,
  cjs: LanguageName.JAVASCRIPT,
  py: LanguageName.PYTHON,
  pyw: LanguageName.PYTHON,
  pyi: LanguageName.PYTHON,
  el: LanguageName.ELISP,
  emacs: LanguageName.ELISP,
  ex: LanguageName.ELIXIR,
  exs: LanguageName.ELIXIR,
  go: LanguageName.GO,
  eex: LanguageName.EMBEDDED_TEMPLATE,
  heex: LanguageName.EMBEDDED_TEMPLATE,
  leex: LanguageName.EMBEDDED_TEMPLATE,
  html: LanguageName.HTML,
  htm: LanguageName.HTML,
  java: LanguageName.JAVA,
  lua: LanguageName.LUA,
  luau: LanguageName.LUA,
  ocaml: LanguageName.OCAML,
  ml: LanguageName.OCAML,
  mli: LanguageName.OCAML,
  ql: LanguageName.QL,
  res: LanguageName.RESCRIPT,
  resi: LanguageName.RESCRIPT,
  rb: LanguageName.RUBY,
  erb: LanguageName.RUBY,
  rs: LanguageName.RUST,
  rdl: LanguageName.SYSTEMRDL,
  toml: LanguageName.TOML,
  sol: LanguageName.SOLIDITY,
};

export const IGNORE_PATH_PATTERNS: Partial<Record<LanguageName, RegExp[]>> = {
  [LanguageName.TYPESCRIPT]: [/.*node_modules/],
  [LanguageName.JAVASCRIPT]: [/.*node_modules/],
};

export async function getParserForFile(filepath: string) {
  try {
    await Parser.init();
    const parser = new Parser();

    const language = await getLanguageForFile(filepath);
    if (!language) {
      return undefined;
    }

    parser.setLanguage(language);

    return parser;
  } catch (e) {
    console.debug("Unable to load language for file", filepath, e);
    return undefined;
  }
}

const nameToLanguage = new Map<string, Language>();

export async function getLanguageForFile(
  filepath: string,
): Promise<Language | undefined> {
  try {
    await Parser.init();
    const extension = getUriFileExtension(filepath);

    const languageName = supportedLanguages[extension];
    if (!languageName) {
      return undefined;
    }
    let language = nameToLanguage.get(languageName);

    if (!language) {
      language = await loadLanguageForFileExt(extension);
      nameToLanguage.set(languageName, language);
    }
    return language;
  } catch (e) {
    console.debug("Unable to load language for file", filepath, e);
    return undefined;
  }
}

export const getFullLanguageName = (filepath: string) => {
  const extension = getUriFileExtension(filepath);
  return supportedLanguages[extension];
};

export async function getQueryForFile(
  filepath: string,
  queryPath: string,
): Promise<Parser.Query | undefined> {
  const language = await getLanguageForFile(filepath);
  if (!language) {
    return undefined;
  }

  const sourcePath = path.join(
    __dirname,
    "..",
    ...(process.env.NODE_ENV === "test"
      ? ["extensions", "vscode", "tree-sitter"]
      : ["tree-sitter"]),
    queryPath,
  );
  if (!fs.existsSync(sourcePath)) {
    return undefined;
  }
  const querySource = fs.readFileSync(sourcePath).toString();

  const query = language.query(querySource);
  return query;
}

async function loadLanguageForFileExt(
  fileExtension: string,
): Promise<Language> {
  const wasmPath = path.join(
    __dirname,
    ...(process.env.NODE_ENV === "test"
      ? ["node_modules", "tree-sitter-wasms", "out"]
      : ["tree-sitter-wasms"]),
    `tree-sitter-${supportedLanguages[fileExtension]}.wasm`,
  );
  return await Parser.Language.load(wasmPath);
}

// ==================== 符号提取改进部分 ====================

// 创建符号对象的辅助函数
function createSymbol(
  filepath: string,
  node: Parser.SyntaxNode,
  name: string
): SymbolWithRange {
  return {
    filepath,
    type: node.type,
    name,
    range: {
      start: {
        character: node.startPosition.column,
        line: node.startPosition.row,
      },
      end: {
        character: node.endPosition.column + 1,
        line: node.endPosition.row + 1,
      },
    },
    content: node.text,
  };
}

// 1. C++ 专用符号提取函数
function extractSymbolsForCpp(
  node: Parser.SyntaxNode,
  symbols: SymbolWithRange[],
  filepath: string
) {
  // 处理 C++ 特有的符号类型
  switch (node.type) {
    case "function_definition": {
      // 函数定义：在 declarator 中查找 identifier
      const declarator = node.children.find(
        (child) =>
          child.type === "function_declarator" ||
          child.type === "init_declarator" ||
          child.type === "declarator"
      );
      
      if (declarator) {
        // 在 declarator 中查找 identifier
        const identifier = declarator.children.find(
          (child) => child.type === "identifier"
        );
        if (identifier?.text) {
          symbols.push(createSymbol(filepath, node, identifier.text));
        }
      }
      break;
    }
    
    case "declaration": {
      // 检查是否是函数声明（包含 function_declarator）
      const functionDeclarator = node.children.find(
        (child) => child.type === "function_declarator"
      );
      
      if (functionDeclarator) {
        // 函数声明
        const identifier = functionDeclarator.children.find(
          (child) => child.type === "identifier"
        );
        if (identifier?.text) {
          symbols.push(createSymbol(filepath, node, identifier.text));
        }
      } else {
        // 可能是变量声明
        const initDeclarator = node.children.find(
          (child) => child.type === "init_declarator"
        );
        if (initDeclarator) {
          const identifier = initDeclarator.children.find(
            (child) => child.type === "identifier"
          );
          if (identifier?.text) {
            symbols.push(createSymbol(filepath, node, identifier.text));
          }
        }
      }
      break;
    }
    
    case "class_specifier":
    case "struct_specifier": {
      // 类/结构体定义
      const classNameNode = node.children.find(
        (child) => child.type === "type_identifier"
      );
      if (classNameNode?.text) {
        symbols.push(createSymbol(filepath, node, classNameNode.text));
      }
      break;
    }
    
    case "namespace_definition": {
      // 命名空间定义
      const nameNode = node.children.find(
        (child) => child.type === "identifier"
      );
      if (nameNode?.text) {
        symbols.push(createSymbol(filepath, node, nameNode.text));
      }
      break;
    }

    case "alias_declaration": {
      // 类型别名 (using 或 typedef)
      const identifier = node.children.find(
        (child) => child.type === "type_identifier"
      );
      if (identifier?.text) {
        symbols.push(createSymbol(filepath, node, identifier.text));
      }
      break;
    }
  }
  
  // 递归处理子节点
  node.children.forEach((child) =>
    extractSymbolsForCpp(child, symbols, filepath)
  );
}

// 2. 原有的通用符号提取函数（保持向后兼容）
function extractSymbolsGeneric(
  node: Parser.SyntaxNode,
  symbols: SymbolWithRange[],
  filepath: string
) {
  const GET_SYMBOLS_FOR_NODE_TYPES: Parser.SyntaxNode["type"][] = [
    "class_declaration",
    "class_definition",
    "function_item",
    "function_definition",
    "method_declaration",
    "method_definition",
    "generator_function_declaration",
  ];

  if (GET_SYMBOLS_FOR_NODE_TYPES.includes(node.type)) {
    let identifier: Parser.SyntaxNode | undefined = undefined;
    for (let i = node.children.length - 1; i >= 0; i--) {
      if (
        node.children[i].type === "identifier" ||
        node.children[i].type === "property_identifier"
      ) {
        identifier = node.children[i];
        break;
      }
    }

    if (identifier?.text) {
      symbols.push(createSymbol(filepath, node, identifier.text));
    }
  }
  
  node.children.forEach((child) =>
    extractSymbolsGeneric(child, symbols, filepath)
  );
}

// 3. 改进的 getSymbolsForFile 函数（支持语言分派）
export async function getSymbolsForFile(
  filepath: string,
  contents: string,
): Promise<SymbolWithRange[] | undefined> {
  const parser = await getParserForFile(filepath);
  if (!parser) {
    console.debug(`No parser available for file: ${filepath}`);
    return;
  }

  let tree: Parser.Tree;
  try {
    tree = parser.parse(contents);
  } catch (e) {
    console.log(`Error parsing file: ${filepath}`, e);
    return;
  }

  const symbols: SymbolWithRange[] = [];
  const language = getFullLanguageName(filepath);

  // 根据语言选择不同的提取策略
  if (language === LanguageName.CPP) {
    console.debug(`Using C++-specific extraction for: ${filepath}`);
    extractSymbolsForCpp(tree.rootNode, symbols, filepath);
  } else if (language === LanguageName.C) {
    // C 语言也可以使用类似 C++ 的提取逻辑
    console.debug(`Using C++-style extraction for C: ${filepath}`);
    extractSymbolsForCpp(tree.rootNode, symbols, filepath);
  } else {
    console.debug(`Using generic extraction for: ${filepath} (${language})`);
    extractSymbolsGeneric(tree.rootNode, symbols, filepath);
  }

  // 调试输出
  if (symbols.length > 0) {
    console.debug(`Found ${symbols.length} symbol(s) in ${filepath}:`);
    symbols.forEach(symbol => {
      console.debug(`  - ${symbol.type}: ${symbol.name}`);
    });
  }

  return symbols;
}

// 4. 调试函数（用于诊断解析问题）
export function debugSyntaxTree(
  node: Parser.SyntaxNode,
  depth = 0,
  maxDepth = 3,
  filterTypes?: string[]
) {
  const indent = "  ".repeat(depth);
  
  const shouldDisplay = !filterTypes || 
    filterTypes.some(pattern => node.type.includes(pattern));
  
  if (shouldDisplay && depth <= maxDepth) {
    const preview = node.text.length > 60 
      ? `${node.text.substring(0, 60)}...` 
      : node.text;
    console.log(`${indent}${node.type}: "${preview}"`);
    
    if (depth < maxDepth) {
      node.children.forEach((child) => {
        console.log(`${indent}  -> child type: ${child.type}`);
      });
    }
  }
  
  if (depth < maxDepth) {
    node.children.forEach((child) =>
      debugSyntaxTree(child, depth + 1, maxDepth, filterTypes)
    );
  }
}

// 5. 测试函数（快速验证 C++ 解析效果）
export async function testCppParsing(customCode?: string) {
  const testCode = customCode || `
#include <vector>

namespace my_namespace {
class MyClass {
public:
    void myMethod() {}
    static int staticMethod() { return 0; }
    int memberVariable;
};

void freeFunction(int param) {
    // do something
}

template<typename T>
T templateFunction(T value) {
    return value;
}

struct MyStruct {
    int x;
    int y;
};
}
`;

  console.log("=== Testing C++ Parsing ===");
  const symbols = await getSymbolsForFile("test.cpp", testCode);
  
  if (symbols && symbols.length > 0) {
    console.log(`✅ Successfully extracted ${symbols.length} symbols:`);
    console.log("Symbols found:");
    symbols.forEach(symbol => {
      console.log(`  ${symbol.type}: ${symbol.name}`);
    });
    
    // 输出详细信息
    console.log("\nDetailed symbol information:");
    symbols.forEach((symbol, index) => {
      console.log(`\n[${index + 1}] ${symbol.name} (${symbol.type})`);
      console.log(`    Lines: ${symbol.range.start.line + 1}-${symbol.range.end.line + 1}`);
      console.log(`    Preview: ${symbol.content.substring(0, 80)}...`);
    });
  } else {
    console.log("❌ No symbols extracted.");
    console.log("\nPossible issues:");
    console.log("  1. tree-sitter-cpp.wasm might not be loaded correctly");
    console.log("  2. Check if the wasm file exists in tree-sitter-wasms/ directory");
    console.log("  3. The node types in actual AST might differ from expected");
    console.log("\nTo debug, you can:");
    console.log("  1. Call debugSyntaxTree() on the parsed tree");
    console.log("  2. Check console for parser initialization errors");
    console.log("  3. Verify the wasm file path is correct");
  }
  
  return symbols;
}

// 6. 批量解析函数（保持不变）
export async function getSymbolsForManyFiles(
  uris: string[],
  ide: IDE,
): Promise<FileSymbolMap> {
  const filesAndSymbols = await Promise.all(
    uris.map(async (uri): Promise<[string, SymbolWithRange[]]> => {
      const contents = await ide.readFile(uri);
      let symbols = undefined;
      try {
        symbols = await getSymbolsForFile(uri, contents);
      } catch (e) {
        console.error(`Failed to get symbols for ${uri}:`, e);
      }
      return [uri, symbols ?? []];
    }),
  );
  return Object.fromEntries(filesAndSymbols);
}

// 7. 新增：获取语法树的原始数据（用于高级调试）
export async function getRawSyntaxTree(filepath: string, contents: string) {
  const parser = await getParserForFile(filepath);
  if (!parser) {
    return null;
  }
  
  try {
    const tree = parser.parse(contents);
    return tree;
  } catch (e) {
    console.error(`Error parsing file for raw tree: ${filepath}`, e);
    return null;
  }
}

// 8. 新增：检查是否支持某种语言
export function isLanguageSupported(filepath: string): boolean {
  const extension = getUriFileExtension(filepath);
  return extension in supportedLanguages;
}
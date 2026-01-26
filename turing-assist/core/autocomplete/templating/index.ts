import Handlebars from "handlebars";
import { CompletionOptions } from "../..";
import {
  countTokens,
  pruneByFunctionAnalysis,
  pruneLinesFromBottom, pruneLinesFromTop
} from "../../llm/countTokens";
import { getSymbolsForFile } from "../../util/treeSitter";
import { getUriPathBasename } from "../../util/uri";
import { AutocompleteLanguageInfo } from "../constants/AutocompleteLanguageInfo";
import { SnippetPayload } from "../snippets";
import { HelperVars } from "../util/HelperVars";
import {
  AutocompleteTemplate,
  getTemplateForModel,
} from "./AutocompleteTemplate";
import { getSnippets } from "./filtering";
import { formatSnippets } from "./formatting";
import { getStopTokens } from "./getStopTokens";
function getTemplate(helper: HelperVars): AutocompleteTemplate {
  if (helper.options.template) {
    return {
      template: helper.options.template,
      completionOptions: {},
      compilePrefixSuffix: undefined,
    };
  }
  return getTemplateForModel(helper.modelName);
}

function renderStringTemplate(
  template: string,
  prefix: string,
  suffix: string,
  lang: AutocompleteLanguageInfo,
  filepath: string,
  reponame: string,
) {
  const filename = getUriPathBasename(filepath);
  const compiledTemplate = Handlebars.compile(template);

  return compiledTemplate({
    prefix,
    suffix,
    filename,
    reponame,
    language: lang.name,
  });
}

export async function renderPrompt({
  snippetPayload,
  workspaceDirs,
  helper,
  providerName,
}: {
  snippetPayload: SnippetPayload;
  workspaceDirs: string[];
  helper: HelperVars;
  providerName: string;
}): Promise<{
  prompt: string;
  prefix: string;
  suffix: string;
  completionOptions: Partial<CompletionOptions> | undefined;
}>  {
  // If prefix is manually passed
  let prefix = helper.input.manuallyPassPrefix || helper.prunedPrefix;
  let suffix = helper.input.manuallyPassPrefix ? "" : helper.prunedSuffix;
  if (suffix === "") {
    suffix = "\n";
  }
  // 这里获取原始不经过删减的前缀和后缀
  let fullPrefix = helper.input.manuallyPassPrefix || helper.fullPrefix;
  let fullSuffix = helper.input.manuallyPassPrefix ? "" : helper.fullSuffix;

  let clipboardContent = snippetPayload.clipboardSnippets?.[0]?.content ?? null;
  
  let lastVisitedFileContent = snippetPayload.recentlyVisitedRangesSnippets?.[0]?.filecontents ?? null;

  let lastVisitedFileToken = 0;

  // 判断lastVisitedFile 是否为null
    if(lastVisitedFileContent !== null) {
      lastVisitedFileToken = countTokens(lastVisitedFileContent);
      // 注意这里要把0.2 改回去helper.options.lastVisitedFilePercentage
      if(lastVisitedFileToken > helper.options.lastVisitedFilePercentage * helper.options.maxPromptTokens) {
        lastVisitedFileContent = pruneLinesFromBottom(lastVisitedFileContent,helper.options.lastVisitedFilePercentage * helper.options.maxPromptTokens,helper.modelName)
        lastVisitedFileToken = helper.options.lastVisitedFilePercentage * helper.options.maxPromptTokens
      }
    }
  let clipboardToken  = 0;

  // 判断clipboardContent 是否为null
    if(clipboardContent !== null) {
      clipboardToken = countTokens(clipboardContent);
      // 这里注意要把0.1该回 helper.options.chipboardPercentage
      if(clipboardToken > helper.options.chipboardPercentage * helper.options.maxPromptTokens) {
        clipboardContent = pruneLinesFromBottom(clipboardContent, helper.options.chipboardPercentage * helper.options.maxPromptTokens,helper.modelName)
        clipboardToken = helper.options.chipboardPercentage * helper.options.maxPromptTokens
      }
    }

    // 获取补全文件能使用的token数量
    const maxCompletionFileToken = helper.options.maxPromptTokens - clipboardToken - lastVisitedFileToken;
    const maxCompletionPrefixToken = maxCompletionFileToken * helper.options.prefixPercentage;
    const maxCompletionSuffixToken = maxCompletionFileToken - maxCompletionPrefixToken;
    
    let fullPrefixToken = 0
    fullPrefixToken = countTokens(fullPrefix);
    if(fullPrefixToken > maxCompletionPrefixToken) {
        // 分别对前缀和后缀进行文件解析
        const prefixFunctionAnalysis = await getSymbolsForFile(helper.input.filepath,fullPrefix);
        // 判断是数组并且数组跟
        if (Array.isArray(prefixFunctionAnalysis) && prefixFunctionAnalysis.some(item => item.type === 'function_definition')) {
            const filterPrefixFunctionAnalysis = prefixFunctionAnalysis.filter(item => item.type === 'function_definition')
            // 调用新的函数分析删除函数
            fullPrefix = pruneByFunctionAnalysis(
                fullPrefix,
                maxCompletionPrefixToken,
                helper.modelName,
                filterPrefixFunctionAnalysis
            );
            }else {
              fullPrefix = pruneLinesFromTop(fullPrefix,maxCompletionPrefixToken,helper.modelName)
            }
      }

    let fullSuffixToken = 0;
    fullSuffixToken = countTokens(fullSuffix);
    if(fullSuffixToken > maxCompletionSuffixToken) {
    const suffixFunctionAnalysis  = await getSymbolsForFile(helper.input.filepath,fullSuffix);
    if (Array.isArray(suffixFunctionAnalysis) && suffixFunctionAnalysis.some(item => item.type === 'function_definition')) {
        const filterSuffixFunctionAnalysis  = suffixFunctionAnalysis.filter(item => item.type === 'function_definition')
         // 调用新的函数分析删除函数
        fullSuffix = pruneByFunctionAnalysis(
            fullSuffix,
            maxCompletionSuffixToken,
            helper.modelName,
            filterSuffixFunctionAnalysis,
            true
        );
        }else {
          fullSuffix = pruneLinesFromTop(fullSuffix,maxCompletionSuffixToken,helper.modelName)
        }
        }



  // 首先获取用户上一次访问文件，计算其token，如果小于 比例token 不处理，如果大于，则从后往前依次按行删减，知道满足其token小于最大比例token
  
  const reponame = getUriPathBasename(workspaceDirs[0] ?? "myproject");

  const { template, compilePrefixSuffix, completionOptions } =
    getTemplate(helper);
  const snippets = getSnippets(helper, snippetPayload);

  // Some models have prompts that need two passes. This lets us pass the compiled prefix/suffix
  // into either the 2nd template to generate a raw string, or to pass prefix, suffix to a FIM endpoint
  if (compilePrefixSuffix) {
    [prefix, suffix] = compilePrefixSuffix(
      prefix,
      suffix,
      helper.filepath,
      reponame,
      snippets,
      helper.workspaceUris,
    );
  } else {
    const formattedSnippets = formatSnippets(helper, snippets, workspaceDirs);
    // 提取文件路径
    const path = formattedSnippets?.match(/(\S+\.\w+)$/)?.[1] || null;

    if( ['xAI','scaleway','novita'].includes(providerName)) {
      if (providerName === 'novita') {
          prefix = `${clipboardContent}${lastVisitedFileContent}${fullPrefix}`
          suffix = fullSuffix
        }
       // 如果有路径且不是seed-coder-8b模型，则添加到前缀
       if (path && providerName === 'xAI') {
          prefix = `Path: ${path}\n${prefix}`;
       }
    } else {
       prefix = [formattedSnippets, prefix].join("\n");
    }
  }

  const prompt =
    // Templates can be passed as a Handlebars template string or a function
    typeof template === "string"
      ? renderStringTemplate(
          template,
          prefix,
          suffix,
          helper.lang,
          helper.filepath,
          reponame,
        )
      : template(
          prefix,
          suffix,
          helper.filepath,
          reponame,
          helper.lang.name,
          snippets,
          helper.workspaceUris,
        );

  const stopTokens = getStopTokens(
    completionOptions,
    helper.lang,
    helper.modelName,
  );

  return {
    prompt,
    prefix,
    suffix,
    completionOptions: {
      ...completionOptions,
      stop: stopTokens,
    },
  };
}

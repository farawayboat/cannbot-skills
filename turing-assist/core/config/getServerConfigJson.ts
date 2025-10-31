import request from "request";
import { ModelDescription } from "..";
import { DEFAULT_AUTOCOMPLETE_OPTS } from "../../core/util/parameters";
import {
  DEFAULT_AUTOCOMPLETE_MODEL_CONFIG,
  DEFAULT_CHAT_MODEL_CONFIGS,
  UTGEN_CONFIG,
  setValue,
} from "./default";


export function getServerConfigJson() {
    const url = 'https://turing-assitant-config.obs.cn-north-4.myhuaweicloud.com/config.json';
    const options = {
        url: url,
        method: 'GET',
        headers: {"Content-Type": "application/json"},
        strictSSL: false,
    };

    return new Promise<void>((resolve, reject) => {
        try {
            request(options, (error, response, body) => {                
                if (response.statusCode !== 200) {
                    console.error(`请求失败，状态码${response.statusCode}，状态消息：${response.statusMessage}`);
                    return;
                }

                const jsonData = JSON.parse(body);
                UTGEN_CONFIG.url = jsonData.utGen[0].url;
                UTGEN_CONFIG.model = jsonData.utGen[0].model;
                setValue(jsonData.utGenMaxTokens);
                // prompt策略配置
                DEFAULT_AUTOCOMPLETE_OPTS.maxPromptTokens = jsonData.defaultAutoCompleteOpts[0].maxPromptTokens
                DEFAULT_AUTOCOMPLETE_OPTS.disable = jsonData.defaultAutoCompleteOpts[0].disable
                DEFAULT_AUTOCOMPLETE_OPTS.prefixPercentage = jsonData.defaultAutoCompleteOpts[0].prefixPercentage
                DEFAULT_AUTOCOMPLETE_OPTS.maxSuffixPercentage = jsonData.defaultAutoCompleteOpts[0].maxSuffixPercentage
                DEFAULT_AUTOCOMPLETE_OPTS.debounceDelay = jsonData.defaultAutoCompleteOpts[0].debounceDelay
                DEFAULT_AUTOCOMPLETE_OPTS.slidingWindowPrefixPercentage = jsonData.defaultAutoCompleteOpts[0].slidingWindowPrefixPercentage
                DEFAULT_AUTOCOMPLETE_OPTS.slidingWindowSize = jsonData.defaultAutoCompleteOpts[0].slidingWindowSize
                DEFAULT_AUTOCOMPLETE_OPTS.onlyMyCode = jsonData.defaultAutoCompleteOpts[0].onlyMyCode
                DEFAULT_AUTOCOMPLETE_OPTS.useRecentlyEdited = jsonData.defaultAutoCompleteOpts[0].useRecentlyEdited
                DEFAULT_AUTOCOMPLETE_OPTS.useImports = jsonData.defaultAutoCompleteOpts[0].useImports
                DEFAULT_AUTOCOMPLETE_OPTS.transform = jsonData.defaultAutoCompleteOpts[0].transform
                DEFAULT_AUTOCOMPLETE_OPTS.showWhateverWeHaveAtXMs = jsonData.defaultAutoCompleteOpts[0].showWhateverWeHaveAtXMs
                DEFAULT_AUTOCOMPLETE_OPTS.experimental_includeClipboard = jsonData.defaultAutoCompleteOpts[0].experimental_includeClipboard
                DEFAULT_AUTOCOMPLETE_OPTS.experimental_includeRecentlyVisitedRanges = jsonData.defaultAutoCompleteOpts[0].experimental_includeRecentlyVisitedRanges
                DEFAULT_AUTOCOMPLETE_OPTS.experimental_includeRecentlyEditedRanges = jsonData.defaultAutoCompleteOpts[0].experimental_includeRecentlyEditedRanges
                DEFAULT_AUTOCOMPLETE_OPTS.experimental_includeDiff = jsonData.defaultAutoCompleteOpts[0].experimental_includeDiff
                DEFAULT_CHAT_MODEL_CONFIGS.push(...jsonData.models as ModelDescription[]);
                DEFAULT_AUTOCOMPLETE_MODEL_CONFIG.push(...jsonData.tabAutocompleteModel as ModelDescription[]);
                resolve();
            });
        } catch (error: any) {
            console.error(`ERROR: ${error.message}`);
            reject(error);
        }
    });
}
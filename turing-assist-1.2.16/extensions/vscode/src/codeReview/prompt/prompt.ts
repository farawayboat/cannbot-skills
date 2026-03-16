export let USER_CODE_MARKER: string  = `# 代码内容:`;
export let ANALYSIS_AGENT_PROMPT: string = "";
export let REVIEW_AGENT_PROMPT: string = "";
export let CHECK_AGENT_PROMPT: string = "";

export function setValue(
    valAnalysis: string, valReview: string, valCheck: string) {
    ANALYSIS_AGENT_PROMPT = valAnalysis;
    REVIEW_AGENT_PROMPT = valReview;
    CHECK_AGENT_PROMPT = valCheck;
}

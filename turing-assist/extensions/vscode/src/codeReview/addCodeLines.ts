export function addLineNumber(content: string, lineRange: number[]): string {
    const [start, end] = lineRange;
    const lines = content.split(/\r\n|\r|\n/);
    const expectedLineCount = end - start + 1;

    if (lines.length !== expectedLineCount) {
        throw new Error(
            `行数不匹配：代码内容有 ${lines.length} 行，行数范围 [${start}, ${end}] 要求 ${expectedLineCount} 行`
        );
    }

    return lines
        .map((line, index) => {
            const currentLineNum = start + index;
            return `line ${currentLineNum}: ${line}`;
        })
        .join('\n');
}
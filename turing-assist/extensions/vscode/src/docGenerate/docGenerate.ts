import { CLI } from "./cli";

export function execDocsGen(filePath: string) {
    const cli = new CLI();
    cli.run(filePath).catch(console.error);
}
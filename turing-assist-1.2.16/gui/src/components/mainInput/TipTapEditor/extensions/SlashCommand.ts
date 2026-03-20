// Adapted from SlashCommand extension (@tiptap/extension-mention/src/mention.ts)

import { Node } from "@tiptap/core";
import { PluginKey } from "@tiptap/pm/state";
import Suggestion, { SuggestionOptions } from "@tiptap/suggestion";
import { ComboBoxItem } from "../../types";

export type SlashCommandOptions = {
  suggestion: Omit<SuggestionOptions<ComboBoxItem, ComboBoxItem>, "editor">;
};

export const SlashCommand = Node.create<SlashCommandOptions>({
  name: "slash-command",

  addOptions() {
    return {
      suggestion: {
        allow: ({ editor }) =>
          // the first character is "/". we want to avoid slash commands when there is a space after it
          editor.getText().at(1) !== " ",
        char: "/",
        pluginKey: new PluginKey(this.name),
        startOfLine: true,
        command: ({ editor, range, props }) => {
          console.log("[SlashCommand] Command called with props:", props);
          // First delete the slash character and any text after it
          editor.chain().focus().deleteRange(range).run();

          // Check if this is an action type (like skills)
          if (props.type === "action" && props.action) {
            console.log("[SlashCommand] Action type detected, calling action");
            props.action();
          } else {
            console.log("[SlashCommand] Inserting prompt");
            editor.commands.insertPrompt(props);
          }
        },
      },
    };
  },

  group: "inline",
  inline: true,
  selectable: false,
  atom: true,

  // We don't need attributes since we won't be rendering any node
  addAttributes() {
    return {};
  },

  // No need to parse HTML since we're not rendering anything
  parseHTML() {
    return [];
  },

  addProseMirrorPlugins() {
    return [
      Suggestion({
        editor: this.editor,
        ...this.options.suggestion,
      }),
    ];
  },
});
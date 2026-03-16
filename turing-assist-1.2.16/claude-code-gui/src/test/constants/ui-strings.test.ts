import { describe, it, expect } from "vitest";
import { zhCN } from "../../shared/i18n/locales/zh-CN";

describe("i18n translations", () => {
    it("should export MODAL_TITLES", () => {
        expect(zhCN.MODAL_TITLES).toBeDefined();
        expect(typeof zhCN.MODAL_TITLES).toBe("object");
        expect(zhCN.MODAL_TITLES.SETTINGS).toBe("设置");
    });

    it("should export PLACEHOLDERS", () => {
        expect(zhCN.PLACEHOLDERS).toBeDefined();
        expect(typeof zhCN.PLACEHOLDERS).toBe("object");
        expect(zhCN.PLACEHOLDERS.MESSAGE_INPUT).toBe("向CANNBot提问...");
    });

    it("should export UI_LABEL_LABELS", () => {
        expect(zhCN.UI_LABELS).toBeDefined();
        expect(typeof zhCN.UI_LABELS).toBe("object");
        expect(zhCN.UI_LABELS.COPY).toBe("复制");
    });
});

/**
 * i18n Configuration and Utilities
 *
 * Provides internationalization support for the application.
 * Currently supports Chinese (Simplified) with English as fallback.
 *
 * @module i18n/i18n
 */

import { zhCN } from "./locales/zh-CN";

export type SupportedLocale = "en" | "zh-CN";

export interface I18nConfig {
    locale: SupportedLocale;
}

class I18n {
    private currentLocale: SupportedLocale = "zh-CN";
    private translations: Record<SupportedLocale, unknown> = {
        "en": {},
        "zh-CN": zhCN,
    };

    constructor(config?: I18nConfig) {
        if (config?.locale) {
            this.currentLocale = config.locale;
        }
    }

    setLocale(locale: SupportedLocale): void {
        this.currentLocale = locale;
    }

    getLocale(): SupportedLocale {
        return this.currentLocale;
    }

    t(key: string, params?: Record<string, string>): string {
        const keys = key.split(".");
        let value: unknown = this.translations[this.currentLocale];

        for (const k of keys) {
            if (value && typeof value === "object" && k in value) {
                value = (value as Record<string, unknown>)[k];
            } else {
                value = undefined;
                break;
            }
        }

        if (typeof value !== "string") {
            return key;
        }

        let result = value;

        if (params) {
            Object.entries(params).forEach(([param, replacement]) => {
                result = result.replace(new RegExp(`{${param}}`, "g"), replacement);
            });
        }

        return result;
    }
}

export const i18n = new I18n({ locale: "zh-CN" });

export const t = i18n.t.bind(i18n);
export const setLocale = i18n.setLocale.bind(i18n);
export const getLocale = i18n.getLocale.bind(i18n);

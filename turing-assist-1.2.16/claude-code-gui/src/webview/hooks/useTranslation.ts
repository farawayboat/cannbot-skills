/**
 * React Hook for Internationalization
 *
 * Provides access to i18n translations and locale management in React components.
 *
 * @module hooks/useTranslation
 */

import { useState, useCallback } from "react";
import { t, setLocale, getLocale, type SupportedLocale } from "@shared/i18n/i18n";

export function useTranslation() {
    const [locale, setLocaleState] = useState<SupportedLocale>(getLocale());

    const changeLocale = useCallback((newLocale: SupportedLocale) => {
        setLocale(newLocale);
        setLocaleState(newLocale);
    }, []);

    return {
        t,
        locale,
        changeLocale,
    };
}

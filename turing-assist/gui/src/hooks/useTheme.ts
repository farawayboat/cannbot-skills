import { useState, useEffect } from "react";

export type ThemeMode = "light" | "dark";

/**
 * Detect VSCode theme from document body class
 */
function detectTheme(): ThemeMode {
  if (typeof document === "undefined") {
    return "dark";
  }

  const body = document.body;

  // Check for VSCode theme classes
  if (body.classList.contains("vscode-light")) {
    return "light";
  }
  if (body.classList.contains("vscode-dark")) {
    return "dark";
  }
  if (body.classList.contains("vscode-high-contrast")) {
    return "dark";
  }
  if (body.classList.contains("vscode-high-contrast-light")) {
    return "light";
  }

  // Fallback: check background color luminance
  const bgColor = getComputedStyle(body).backgroundColor;
  if (bgColor) {
    const match = bgColor.match(/rgba?\((\d+),\s*(\d+),\s*(\d+)/);
    if (match) {
      const r = parseInt(match[1], 10);
      const g = parseInt(match[2], 10);
      const b = parseInt(match[3], 10);
      const luminance = (0.299 * r + 0.587 * g + 0.114 * b) / 255;
      return luminance < 0.5 ? "dark" : "light";
    }
  }

  return "dark";
}

/**
 * Hook to detect and track VSCode theme changes
 * Automatically updates when user switches theme
 */
export function useTheme(): ThemeMode {
  const [theme, setTheme] = useState<ThemeMode>(() => {
    if (typeof document !== "undefined") {
      return detectTheme();
    }
    return "dark";
  });

  useEffect(() => {
    if (typeof document === "undefined") {
      return;
    }

    // Observe body class changes for theme detection
    const observer = new MutationObserver(() => {
      const newTheme = detectTheme();
      if (newTheme !== theme) {
        setTheme(newTheme);
      }
    });

    observer.observe(document.body, {
      attributes: true,
      attributeFilter: ["class"],
    });

    return () => {
      observer.disconnect();
    };
  }, [theme]);

  return theme;
}

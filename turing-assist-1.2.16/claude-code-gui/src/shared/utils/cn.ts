/**
 * ClassName utility function
 *
 * Uses clsx for conditional class concatenation and tailwind-merge for deduplication
 *
 * @module shared/utils/cn
 */

import { type ClassValue, clsx } from "clsx"
import { twMerge } from "tailwind-merge"

/**
 * Combines class names conditionally with Tailwind CSS class deduplication
 */
export function cn(...inputs: ClassValue[]): string {
	return twMerge(clsx(inputs))
}

/**
 * Default export
 */
export default cn;

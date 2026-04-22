/**
 * relativeTime
 *
 * Minimal Chinese-localised relative-time formatter. Avoids a runtime dep on
 * dayjs/date-fns; the 8 buckets here are all the homepage ever renders.
 */

const MINUTE = 60_000;
const HOUR = 60 * MINUTE;
const DAY = 24 * HOUR;

export function relativeTime(ts: number | undefined | null, now: number = Date.now()): string {
    if (ts === undefined || ts === null || !Number.isFinite(ts)) return "";
    const diff = now - ts;
    if (diff < 10_000) return "刚刚";
    if (diff < MINUTE) return `${Math.max(1, Math.floor(diff / 1000))} 秒前`;
    if (diff < HOUR) return `${Math.floor(diff / MINUTE)} 分钟前`;
    if (diff < 2 * HOUR) return "1 小时前";
    if (diff < DAY) return `${Math.floor(diff / HOUR)} 小时前`;
    if (diff < 2 * DAY) return "昨天";
    if (diff < 7 * DAY) return `${Math.floor(diff / DAY)} 天前`;
    // Fall back to locale date for anything older.
    try {
        return new Date(ts).toLocaleDateString();
    } catch {
        return "";
    }
}

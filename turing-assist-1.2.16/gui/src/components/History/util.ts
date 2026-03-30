import { BaseSessionMetadata } from "core";
import type { RemoteSessionMetadata } from "core/control-plane/client";
import i18n from "../../i18n/config";

function t(key: string): string {
  return i18n.t(key);
}

export const parseDate = (date: string): Date => {
  let dateObj = new Date(date);
  if (isNaN(dateObj.getTime())) {
    dateObj = new Date(parseInt(date));
  }
  return dateObj;
};

export interface SessionGroup {
  label: string;
  sessions: (BaseSessionMetadata | RemoteSessionMetadata)[];
}

export const groupSessionsByDate = (
  sessions: (BaseSessionMetadata | RemoteSessionMetadata)[],
): SessionGroup[] => {
  const yesterday = new Date(Date.now() - 1000 * 60 * 60 * 24);
  const lastWeek = new Date(Date.now() - 1000 * 60 * 60 * 24 * 7);
  const lastMonth = new Date(Date.now() - 1000 * 60 * 60 * 24 * 30);

  const groups: SessionGroup[] = [];

  const todaySessions = sessions.filter(
    (session) => parseDate(session.dateCreated) > yesterday,
  );
  const weekSessions = sessions.filter((session) => {
    const date = parseDate(session.dateCreated);
    return date <= yesterday && date > lastWeek;
  });
  const monthSessions = sessions.filter((session) => {
    const date = parseDate(session.dateCreated);
    return date <= lastWeek && date > lastMonth;
  });
  const olderSessions = sessions.filter(
    (session) => parseDate(session.dateCreated) <= lastMonth,
  );

  if (todaySessions.length > 0)
    groups.push({ label: t("history.today"), sessions: todaySessions });
  if (weekSessions.length > 0)
    groups.push({ label: t("history.thisWeek"), sessions: weekSessions });
  if (monthSessions.length > 0)
    groups.push({ label: t("history.thisMonth"), sessions: monthSessions });
  if (groups.length === 0) return groups;
  if (olderSessions.length > 0)
    groups.push({ label: t("history.older"), sessions: olderSessions });

  return groups;
};
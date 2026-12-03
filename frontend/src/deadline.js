import { pluralDays } from './utils/date';

// Mirrors Settings.deadline_warning_days on the backend: a deadline this close is «скоро».
export const DEADLINE_WARNING_DAYS = 7;

// Quick picks in the deadline field: months from today.
export const DEADLINE_PRESETS = [
  { months: 1, label: '1 міс' },
  { months: 3, label: '3 міс' },
  { months: 6, label: '6 міс' },
];

/** Local date as YYYY-MM-DD (the API's date format). */
export function toIsoDate(d) {
  const pad = n => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}

export function todayIso() {
  return toIsoDate(new Date());
}

export function monthsFromToday(months) {
  const d = new Date();
  d.setMonth(d.getMonth() + months);
  return toIsoDate(d);
}

/** Whole days from today to the deadline; negative once it has passed. */
export function daysLeft(dueIso) {
  const [y, m, d] = dueIso.split('-').map(Number);
  const due = new Date(y, m - 1, d);
  const now = new Date();
  const today = new Date(now.getFullYear(), now.getMonth(), now.getDate());
  return Math.round((due - today) / 86400000);
}

/** 'ok' | 'soon' | 'overdue' */
export function deadlineLevel(dueIso) {
  const left = daysLeft(dueIso);
  if (left < 0) return 'overdue';
  if (left <= DEADLINE_WARNING_DAYS) return 'soon';
  return 'ok';
}

export function formatDue(dueIso) {
  const [y, m, d] = dueIso.split('-');
  return `${d}.${m}.${y}`;
}

/** «лишилось 12 днів» / «спливає сьогодні» / «прострочено на 3 дні» */
export function deadlineRest(dueIso) {
  const left = daysLeft(dueIso);
  if (left < 0) return `прострочено на ${-left} ${pluralDays(-left)}`;
  if (left === 0) return 'спливає сьогодні';
  return `лишилось ${left} ${pluralDays(left)}`;
}

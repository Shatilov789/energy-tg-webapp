// Keys match Permission on the backend (backend/app/models/role.py).
export const PERMISSIONS = [
  { key: 'view', label: 'Перегляд', hint: 'обʼєкти, етапи, переписка, файли' },
  { key: 'comment', label: 'Переписка', hint: 'писати, додавати фото й документи' },
  { key: 'advance', label: 'Етапи', hint: 'закривати етапи' },
  { key: 'objects', label: 'Обʼєкти', hint: 'створювати, змінювати критичність' },
  { key: 'deadlines', label: 'Терміни', hint: 'призначати й переносити' },
];

/** The lines of a role card: what it allows, where, and how many people have it. */
export function describeRole(role) {
  const allowed = PERMISSIONS.filter(p => role.permissions.includes(p.key)).map(p => p.label);
  const processes = role.all_processes ? 'Усі процеси' : role.processes.join(', ') || 'Без процесів';
  return [allowed.join(', ') || 'Без доступів', processes, `Людей: ${role.user_count}`];
}

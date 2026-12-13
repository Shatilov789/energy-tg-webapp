import {
  IconAntenna,
  IconBolt,
  IconBriefcase,
  IconBuildingFactory2,
  IconGavel,
  IconPlug,
  IconSun,
} from '@tabler/icons-react';

// Keys match ProcessDefinition.name on the backend (backend/app/processes/registry.py).
// tone: the process colour class `tone-<tone>` in global.css (table in DESIGN.md § 2).
export const PROCESSES = [
  { key: 'СЕС', label: 'СЕС', hint: 'будівництво сонячних електростанцій', icon: IconSun, tone: 'ses' },
  { key: 'АСКОЕ', label: 'АСКОЕ', hint: 'автоматизований облік електроенергії', icon: IconBolt, tone: 'askoe' },
  { key: 'Стандарти', label: 'Стандарти', hint: 'стандартне приєднання', icon: IconPlug, tone: 'std' },
  { key: 'Нестандарти', label: 'Нестандарти', hint: 'нестандартне приєднання', icon: IconBuildingFactory2, tone: 'nonstd' },
  { key: 'ІП', label: 'ІП', hint: 'інвестиційна програма', icon: IconGavel, tone: 'ip' },
  { key: 'Комерція', label: 'Комерція', hint: 'комерційний процес продажів', icon: IconBriefcase, tone: 'kom' },
  { key: 'Мобільні оператори', label: 'Мобільні оператори', hint: 'обʼєкти Vodafone та Київстар', icon: IconAntenna, tone: 'mob' },
];

export function getProcessTone(processType) {
  return PROCESSES.find(process => process.key === processType)?.tone ?? 'ses';
}

export const DEAL_STATUS_LABELS = { active: 'В роботі', closed: 'Закритий', completed: 'Завершений' };

export const STAGE_STATUS_LABELS = {
  pending: 'Очікує',
  in_progress: 'В роботі',
  done: 'Виконано',
  skipped: 'Пропущено',
};

export function getProcessIcon(processType) {
  return PROCESSES.find(process => process.key === processType)?.icon ?? IconSun;
}

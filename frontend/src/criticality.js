// Object criticality levels, in the order the picker shows them. Look: DESIGN.md, «Метка критичности».
export const CRITICALITY_LEVELS = [
  { value: 'normal', label: 'Звичайний' },
  { value: 'high', label: 'Високий' },
  { value: 'critical', label: 'Критичний' },
];

export function criticalityLabel(value) {
  return CRITICALITY_LEVELS.find(level => level.value === value)?.label ?? value;
}

import { criticalityLabel } from '../criticality';

/** The «Критичний / Високий / Звичайний» pill; children go after the label (e.g. a chevron). */
export default function CriticalityPill({ level, children }) {
  return (
    <span className={`crit-pill crit-pill--${level}`}>
      {criticalityLabel(level)}
      {children}
    </span>
  );
}

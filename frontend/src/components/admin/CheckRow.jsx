import { IconCheck } from '@tabler/icons-react';

export default function CheckRow({ label, hint, checked, disabled = false, onToggle }) {
  return (
    <button type="button" className="remind-row" role="checkbox" aria-checked={checked} disabled={disabled} onClick={onToggle}>
      <span className={`remind-check${checked ? ' on' : ''}`}>{checked && <IconCheck size={14} />}</span>
      <span className="remind-person">
        <span className="remind-name">{label}</span>
        {hint && <span className="remind-hint">{hint}</span>}
      </span>
    </button>
  );
}

import { useNavigate } from 'react-router-dom';
import { IconChevronRight } from '@tabler/icons-react';
import { PROCESSES } from '../../processes';

/** Every business process; a row opens its map. */
export default function ProcessesTab() {
  const navigate = useNavigate();

  return PROCESSES.map(({ key, label, hint, icon: Icon, tone }) => (
    <button
      key={key}
      className="obj-card"
      onClick={() => navigate(`/admin/processes/${encodeURIComponent(key)}`)}
    >
      <span className={`obj-icon tone-${tone}`}><Icon size={22} /></span>
      <span className="process-row-text">
        <span className="process-row-name">{label}</span>
        <span className="process-row-hint">{hint}</span>
      </span>
      <IconChevronRight size={18} color="var(--mu)" />
    </button>
  ));
}

import { useNavigate } from 'react-router-dom';
import { IconBell, IconCheck, IconCircleCheck } from '@tabler/icons-react';
import CriticalityPill from '../CriticalityPill';
import { getProcessIcon, getProcessTone } from '../../processes';
import { deadlineRest, formatDue } from '../../deadline';

function DueCard({ item, reminded, onRemind }) {
  const navigate = useNavigate();
  const ProcessIcon = getProcessIcon(item.process_type);
  return (
    <div className="due-card">
      <button className="due-open" onClick={() => navigate(`/deals/${item.deal_id}`)}>
        <div className={`obj-icon tone-${getProcessTone(item.process_type)}`}>
          <ProcessIcon size={22} />
        </div>
        <div className="obj-main">
          <div className="obj-top">
            <span className="obj-name">{item.client_name}</span>
            {item.criticality !== 'normal' && <CriticalityPill level={item.criticality} />}
          </div>
          <div className="obj-meta">
            {item.process_type}{item.stage_code && ` · етап ${item.stage_code}`}
          </div>
          {item.stage_name && <div className="obj-stage">{item.stage_name}</div>}
          <div className={`due-badge due-badge--${item.level}`}>
            до {formatDue(item.due_date)} · {deadlineRest(item.due_date)}
          </div>
        </div>
      </button>
      <div className="due-actions">
        {reminded && <span className="due-reminded"><IconCheck size={14} /> Нагадано</span>}
        <button className="due-remind" onClick={() => onRemind(item)}>
          <IconBell size={16} /> Нагадати
        </button>
      </div>
    </div>
  );
}

/** Objects whose deadline is close or past, the most overdue first. */
export default function DeadlinesTab({ items, remindedIds, onRemind }) {
  return (
    <>
      {items.length === 0 && (
        <div className="empty-state"><IconCircleCheck size={40} />Прострочених обʼєктів немає</div>
      )}
      {items.map(item => (
        <DueCard key={item.deal_id} item={item} reminded={remindedIds.has(item.deal_id)} onRemind={onRemind} />
      ))}
      <div style={{ height: 20 }} />
    </>
  );
}

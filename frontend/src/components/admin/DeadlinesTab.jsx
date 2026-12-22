import { useNavigate } from 'react-router-dom';
import { IconBell, IconCheck, IconCircleCheck } from '@tabler/icons-react';
import CriticalityPill from '../CriticalityPill';
import DeadlineRequestCard from '../DeadlineRequestCard';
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

/** Open requests to move a deadline first, then objects whose deadline is close or past. */
export default function DeadlinesTab({ requests, items, remindedIds, onRemind, onRequestDecided }) {
  const navigate = useNavigate();
  return (
    <>
      {requests.length > 0 && (
        <>
          <div className="due-section">Запити · {requests.length}</div>
          {requests.map(request => (
            <DeadlineRequestCard
              key={request.id}
              request={request}
              isAdmin
              title={`${request.client_name} · ${request.process_type}`}
              onOpen={() => navigate(`/deals/${request.deal_id}`)}
              onDecided={onRequestDecided}
            />
          ))}
          <div className="due-section">Терміни</div>
        </>
      )}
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

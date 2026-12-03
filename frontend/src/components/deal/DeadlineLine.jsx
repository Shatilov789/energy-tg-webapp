import { useRef, useState } from 'react';
import { IconCalendar, IconPencil } from '@tabler/icons-react';
import { api } from '../../api/client';
import { deadlineLevel, deadlineRest, formatDue, todayIso } from '../../deadline';
import DeadlinePicker from '../DeadlinePicker';

const REASON_MAX = 500;

/** An admin moves the deadline ('edit'); anyone else asks an admin to ('request'). */
function DeadlineModal({ deal, mode, onSaved, onClose }) {
  const [value, setValue] = useState(deal.due_date || '');
  const [reason, setReason] = useState('');
  const [saving, setSaving] = useState(false);
  const pressStartedOnBackdrop = useRef(false);
  const isRequest = mode === 'request';
  const canSave = value && value >= todayIso() && value !== deal.due_date && (!isRequest || reason.trim());

  async function save() {
    setSaving(true);
    try {
      onSaved(isRequest
        ? await api.requestDeadlineChange(deal.id, value, reason.trim())
        : await api.setDealDeadline(deal.id, value));
    } catch (err) {
      alert(err.message);
      setSaving(false);
    }
  }

  return (
    <div
      className="comment-overlay"
      onMouseDown={e => { pressStartedOnBackdrop.current = e.target === e.currentTarget; }}
      onClick={e => { if (pressStartedOnBackdrop.current && e.target === e.currentTarget) onClose(); }}
    >
      <div className="comment-modal">
        <h3>{isRequest ? 'Попросити змінити термін' : 'Термін виконання'}</h3>
        {isRequest && <div className="deadline-hint">Термін зміниться, коли адмін погодить запит</div>}
        <DeadlinePicker value={value} onChange={setValue} />
        {isRequest && (
          <textarea
            className="finp deadline-reason"
            rows={3}
            maxLength={REASON_MAX}
            placeholder="Причина *"
            value={reason}
            onChange={e => setReason(e.target.value)}
          />
        )}
        <div style={{ display: 'flex', gap: 8, marginTop: 16 }}>
          <button className="btn-s" style={{ flex: 1 }} onClick={onClose}>Скасувати</button>
          <button className="btn-p" style={{ flex: 1 }} onClick={save} disabled={saving || !canSave}>
            {saving ? 'Збереження...' : isRequest ? 'Надіслати' : 'Зберегти'}
          </button>
        </div>
      </div>
    </div>
  );
}

/**
 * The deadline line in the object header. On an active object an admin taps it to move the deadline;
 * anyone else taps it to ask an admin, unless a request is already waiting.
 */
export default function DeadlineLine({ deal, isAdmin, onChanged }) {
  const [editing, setEditing] = useState(false);
  const active = deal.status === 'active';
  const due = deal.due_date;
  const mode = isAdmin ? 'edit' : 'request';
  const tappable = active && (isAdmin || (due && !deal.pending_deadline_request));
  if (!due && !tappable) return null;

  const level = due && active ? deadlineLevel(due) : 'ok';
  const text = due ? `до ${formatDue(due)}${active ? ` · ${deadlineRest(due)}` : ''}` : 'Термін не задано';
  const content = (
    <>
      <IconCalendar size={14} />
      <span>{text}</span>
      {tappable && <IconPencil size={12} className="deal-due-edit" />}
    </>
  );

  return (
    <>
      {tappable ? (
        <button
          className={`deal-due deal-due--${level}`}
          onClick={() => setEditing(true)}
          aria-label={isAdmin ? 'Змінити термін' : 'Попросити змінити термін'}
        >
          {content}
        </button>
      ) : (
        <div className={`deal-due deal-due--${level}`}>{content}</div>
      )}
      {editing && (
        <DeadlineModal
          deal={deal}
          mode={mode}
          onClose={() => setEditing(false)}
          onSaved={updated => { setEditing(false); onChanged(updated); }}
        />
      )}
    </>
  );
}

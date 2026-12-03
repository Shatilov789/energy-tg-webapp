import { useRef, useState } from 'react';
import { IconCalendar, IconPencil } from '@tabler/icons-react';
import { api } from '../../api/client';
import { deadlineLevel, deadlineRest, formatDue, todayIso } from '../../deadline';
import DeadlinePicker from '../DeadlinePicker';

function DeadlineModal({ deal, onSaved, onClose }) {
  const [value, setValue] = useState(deal.due_date || '');
  const [saving, setSaving] = useState(false);
  const pressStartedOnBackdrop = useRef(false);
  const canSave = value && value >= todayIso() && value !== deal.due_date;

  async function save() {
    setSaving(true);
    try {
      onSaved(await api.setDealDeadline(deal.id, value));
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
        <h3>Термін виконання</h3>
        <DeadlinePicker value={value} onChange={setValue} />
        <div style={{ display: 'flex', gap: 8, marginTop: 16 }}>
          <button className="btn-s" style={{ flex: 1 }} onClick={onClose}>Скасувати</button>
          <button className="btn-p" style={{ flex: 1 }} onClick={save} disabled={saving || !canSave}>
            {saving ? 'Збереження...' : 'Зберегти'}
          </button>
        </div>
      </div>
    </div>
  );
}

/** The deadline line in the object header; an admin taps it to move the deadline of an active object. */
export default function DeadlineLine({ deal, isAdmin, onChanged }) {
  const [editing, setEditing] = useState(false);
  const editable = isAdmin && deal.status === 'active';
  const due = deal.due_date;
  if (!due && !editable) return null;

  const level = due && deal.status === 'active' ? deadlineLevel(due) : 'ok';
  const text = due
    ? `до ${formatDue(due)}${deal.status === 'active' ? ` · ${deadlineRest(due)}` : ''}`
    : 'Термін не задано';
  const content = (
    <>
      <IconCalendar size={14} />
      <span>{text}</span>
      {editable && <IconPencil size={12} className="deal-due-edit" />}
    </>
  );

  return (
    <>
      {editable ? (
        <button className={`deal-due deal-due--${level}`} onClick={() => setEditing(true)} aria-label="Змінити термін">
          {content}
        </button>
      ) : (
        <div className={`deal-due deal-due--${level}`}>{content}</div>
      )}
      {editing && (
        <DeadlineModal
          deal={deal}
          onClose={() => setEditing(false)}
          onSaved={updated => { setEditing(false); onChanged(updated); }}
        />
      )}
    </>
  );
}

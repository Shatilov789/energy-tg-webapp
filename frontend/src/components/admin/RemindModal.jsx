import { useRef, useState } from 'react';
import { IconCheck, IconSend } from '@tabler/icons-react';
import { deadlineRest, formatDue } from '../../deadline';

function roleHint(user, item) {
  const hints = [];
  if (user.id === item.author_id) hints.push('автор');
  if (item.assignee_ids.includes(user.id)) hints.push('етап у роботі');
  return hints.join(' · ');
}

// Choose who gets a reminder about an object's deadline; the author and the assignees start chosen.
export default function RemindModal({ item, users, onSend, onClose }) {
  const [chosen, setChosen] = useState(() => new Set(item.default_recipient_ids));
  const [sending, setSending] = useState(false);
  const pressStartedOnBackdrop = useRef(false);

  const activeUsers = users.filter(u => u.is_active);

  function toggle(userId) {
    setChosen(prev => {
      const next = new Set(prev);
      if (next.has(userId)) next.delete(userId);
      else next.add(userId);
      return next;
    });
  }

  async function handleSend() {
    if (chosen.size === 0) return;
    setSending(true);
    try {
      await onSend([...chosen]);
    } catch (err) {
      alert(err.message);
      setSending(false);
    }
  }

  return (
    <div
      className="comment-overlay"
      onMouseDown={e => { pressStartedOnBackdrop.current = e.target === e.currentTarget; }}
      onClick={e => { if (pressStartedOnBackdrop.current && e.target === e.currentTarget) onClose(); }}
    >
      <div className="comment-modal">
        <h3>Нагадати про термін</h3>
        <div className="remind-where">
          {item.client_name} · до {formatDue(item.due_date)} · {deadlineRest(item.due_date)}
        </div>

        <div className="remind-list">
          {activeUsers.map(user => {
            const on = chosen.has(user.id);
            const hint = roleHint(user, item);
            return (
              <button
                key={user.id}
                className="remind-row"
                role="checkbox"
                aria-checked={on}
                onClick={() => toggle(user.id)}
              >
                <span className={`remind-check${on ? ' on' : ''}`}>{on && <IconCheck size={14} />}</span>
                <span className="remind-person">
                  <span className="remind-name">{user.first_name} {user.last_name || ''}</span>
                  {hint && <span className="remind-hint">{hint}</span>}
                </span>
              </button>
            );
          })}
        </div>

        <div style={{ display: 'flex', gap: 8, marginTop: 16 }}>
          <button className="btn-s" style={{ flex: 1 }} onClick={onClose}>Скасувати</button>
          <button className="btn-p" style={{ flex: 1 }} onClick={handleSend} disabled={sending || chosen.size === 0}>
            {sending ? 'Надсилання...' : <><IconSend size={14} /> Надіслати</>}
          </button>
        </div>
      </div>
    </div>
  );
}

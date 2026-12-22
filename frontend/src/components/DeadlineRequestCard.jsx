import { useRef, useState } from 'react';
import { IconCalendarEvent } from '@tabler/icons-react';
import { api } from '../api/client';
import { formatDue } from '../deadline';

const REASON_MAX = 500;

/** Declining a request: the reason is optional; the worker is told either way. */
function DeclineModal({ onDecline, onClose }) {
  const [reason, setReason] = useState('');
  const [sending, setSending] = useState(false);
  const pressStartedOnBackdrop = useRef(false);

  async function decline() {
    setSending(true);
    try {
      await onDecline(reason.trim() || null);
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
        <h3>Відхилити запит</h3>
        <div className="deadline-hint">Працівник отримає сповіщення</div>
        <textarea
          className="finp deadline-reason"
          rows={3}
          maxLength={REASON_MAX}
          placeholder="Причина (необовʼязково)"
          value={reason}
          onChange={e => setReason(e.target.value)}
        />
        <div style={{ display: 'flex', gap: 8, marginTop: 16 }}>
          <button className="btn-s" style={{ flex: 1 }} onClick={onClose}>Скасувати</button>
          <button className="btn-p" style={{ flex: 1 }} onClick={decline} disabled={sending}>
            {sending ? 'Надсилання...' : 'Відхилити'}
          </button>
        </div>
      </div>
    </div>
  );
}

/**
 * An open request to move a deadline: under the object header, and in the admin's «Терміни» tab.
 * An admin approves or declines it here; everyone else sees that it waits.
 * title, onOpen: optional line above that opens the object (the object's name in the admin list).
 */
export default function DeadlineRequestCard({ request, isAdmin, title, onOpen, onDecided }) {
  const [approving, setApproving] = useState(false);
  const [declineOpen, setDeclineOpen] = useState(false);

  async function approve() {
    setApproving(true);
    try {
      await api.decideDeadlineRequest(request.id, true);
      onDecided(true);
    } catch (err) {
      alert(err.message);
      setApproving(false);
    }
  }

  async function decline(reason) {
    await api.decideDeadlineRequest(request.id, false, reason);
    setDeclineOpen(false);
    onDecided(false);
  }

  return (
    <div className="dl-req">
      {title && <button className="dl-req-title" onClick={onOpen}>{title}</button>}
      <div className="dl-req-head">
        <IconCalendarEvent size={16} />
        <span>Запит: до {formatDue(request.current_due_date)} → до {formatDue(request.proposed_due_date)}</span>
      </div>
      <div className="dl-req-reason">{request.reason}</div>
      <div className="dl-req-meta">{request.requested_by_name}</div>
      {isAdmin ? (
        <div className="dl-req-actions">
          <button className="btn-s dl-req-btn" onClick={() => setDeclineOpen(true)} disabled={approving}>
            Відхилити
          </button>
          <button className="btn-p dl-req-btn" onClick={approve} disabled={approving}>Прийняти</button>
        </div>
      ) : (
        <div className="dl-req-wait">Очікує рішення адміна</div>
      )}
      {declineOpen && <DeclineModal onDecline={decline} onClose={() => setDeclineOpen(false)} />}
    </div>
  );
}

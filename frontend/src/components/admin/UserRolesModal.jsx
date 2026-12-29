import { useRef, useState } from 'react';
import CheckRow from './CheckRow';

// The roles of one worker: what they allow adds up.
export default function UserRolesModal({ user, roles, onSave, onClose }) {
  const [selected, setSelected] = useState(user.role_ids);
  const [saving, setSaving] = useState(false);
  const pressStartedOnBackdrop = useRef(false);

  const toggle = id => setSelected(prev => (prev.includes(id) ? prev.filter(v => v !== id) : [...prev, id]));

  async function handleSave() {
    setSaving(true);
    try {
      await onSave(user.id, selected);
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
      <div className="comment-modal comment-modal--tall">
        <h3>Ролі співробітника</h3>
        <div className="remind-where">{user.first_name} {user.last_name || ''}</div>
        {roles.length === 0 && <div className="remind-hint">Спочатку створіть роль на вкладці «Ролі»</div>}
        {roles.map(role => (
          <CheckRow
            key={role.id}
            label={role.name}
            checked={selected.includes(role.id)}
            onToggle={() => toggle(role.id)}
          />
        ))}
        <div style={{ display: 'flex', gap: 8, marginTop: 16 }}>
          <button className="btn-s" style={{ flex: 1 }} onClick={onClose}>Скасувати</button>
          <button className="btn-p" style={{ flex: 1 }} onClick={handleSave} disabled={saving}>
            {saving ? 'Збереження...' : 'Зберегти'}
          </button>
        </div>
      </div>
    </div>
  );
}

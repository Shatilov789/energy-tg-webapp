import { useRef, useState } from 'react';
import { IconCheck, IconTrash } from '@tabler/icons-react';
import ConfirmDeleteModal from '../deal/ConfirmDeleteModal';
import { PERMISSIONS } from '../../permissions';

function CheckRow({ label, hint, checked, disabled = false, onToggle }) {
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

const toggled = (list, value) => (list.includes(value) ? list.filter(v => v !== value) : [...list, value]);

// A new role (role = null) or an existing one: name, permissions, processes, stage executors.
export default function RoleModal({ role, options, onSave, onDelete, onClose }) {
  const [form, setForm] = useState(() => ({
    name: role?.name ?? '',
    permissions: role?.permissions ?? [],
    all_processes: role?.all_processes ?? false,
    processes: role?.processes ?? [],
    all_executors: role?.all_executors ?? false,
    executors: role?.executors ?? [],
  }));
  const [saving, setSaving] = useState(false);
  const [confirmingDelete, setConfirmingDelete] = useState(false);
  const pressStartedOnBackdrop = useRef(false);

  const set = (name, value) => setForm(prev => ({ ...prev, [name]: value }));
  // Any other permission includes viewing, so it cannot be unchecked then.
  const viewIncluded = form.permissions.some(p => p !== 'view');

  async function handleSave() {
    setSaving(true);
    try {
      await onSave({ ...form, name: form.name.trim() });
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
        <h3>{role ? 'Роль' : 'Нова роль'}</h3>
        <div className="fgrp" style={{ marginTop: 8 }}>
          <label className="flbl">Назва *</label>
          <input
            className="finp"
            maxLength={100}
            placeholder="Монтажник СЕС"
            value={form.name}
            onChange={e => set('name', e.target.value)}
          />
        </div>

        <div className="fgrp">
          <span className="flbl">Доступи</span>
          {PERMISSIONS.map(({ key, label, hint }) => (
            <CheckRow
              key={key}
              label={label}
              hint={hint}
              checked={form.permissions.includes(key) || (key === 'view' && viewIncluded)}
              disabled={key === 'view' && viewIncluded}
              onToggle={() => set('permissions', toggled(form.permissions, key))}
            />
          ))}
        </div>

        <div className="fgrp">
          <span className="flbl">Процеси</span>
          <CheckRow
            label="Усі процеси"
            hint="разом із тими, що зʼявляться"
            checked={form.all_processes}
            onToggle={() => set('all_processes', !form.all_processes)}
          />
          {!form.all_processes && options.processes.map(name => (
            <CheckRow
              key={name}
              label={name}
              checked={form.processes.includes(name)}
              onToggle={() => set('processes', toggled(form.processes, name))}
            />
          ))}
        </div>

        {form.permissions.includes('advance') && (
          <div className="fgrp">
            <span className="flbl">Чиї етапи закриває</span>
            <CheckRow
              label="Усіх виконавців"
              checked={form.all_executors}
              onToggle={() => set('all_executors', !form.all_executors)}
            />
            {!form.all_executors && options.executors.map(name => (
              <CheckRow
                key={name}
                label={name}
                checked={form.executors.includes(name)}
                onToggle={() => set('executors', toggled(form.executors, name))}
              />
            ))}
          </div>
        )}

        {role && (
          <button type="button" className="role-delete" onClick={() => setConfirmingDelete(true)}>
            <IconTrash size={16} /> Видалити роль
          </button>
        )}
        <div style={{ display: 'flex', gap: 8, marginTop: 16 }}>
          <button className="btn-s" style={{ flex: 1 }} onClick={onClose}>Скасувати</button>
          <button className="btn-p" style={{ flex: 1 }} onClick={handleSave} disabled={saving || !form.name.trim()}>
            {saving ? 'Збереження...' : 'Зберегти'}
          </button>
        </div>
      </div>
      {confirmingDelete && (
        <ConfirmDeleteModal
          title="Видалити роль?"
          hint={role.user_count > 0
            ? `Людей із цією роллю: ${role.user_count}. Вони втратять її доступи`
            : 'Цю роль нікому не призначено'}
          onCancel={() => setConfirmingDelete(false)}
          onConfirm={onDelete}
        />
      )}
    </div>
  );
}

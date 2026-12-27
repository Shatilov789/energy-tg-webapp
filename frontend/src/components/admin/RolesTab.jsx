import { useEffect, useState } from 'react';
import { IconChevronRight, IconShieldLock } from '@tabler/icons-react';
import { api } from '../../api/client';
import { describeRole } from '../../permissions';
import RoleModal from './RoleModal';

// The roles and their window. «Нова роль» is the header button of the admin page: it sets `creating`.
export default function RolesTab({ creating, onCreatingDone }) {
  const [roles, setRoles] = useState(null);
  const [options, setOptions] = useState(null);
  const [error, setError] = useState(null);
  const [editing, setEditing] = useState(null);

  useEffect(() => {
    Promise.all([api.getRoles(), api.getRoleOptions()])
      .then(([list, choices]) => { setRoles(list); setOptions(choices); })
      .catch(err => setError(err.message));
  }, []);

  function close() {
    setEditing(null);
    onCreatingDone();
  }

  async function reload() {
    setRoles(await api.getRoles());
    close();
  }

  async function handleSave(data) {
    if (editing) await api.updateRole(editing.id, data);
    else await api.createRole(data);
    await reload();
  }

  async function handleDelete() {
    await api.deleteRole(editing.id);
    await reload();
  }

  if (error) return <div className="error">{error}</div>;
  if (!roles) return null;

  return (
    <>
      {roles.length === 0 && (
        <div className="empty-state"><IconShieldLock size={40} />Ролей немає</div>
      )}
      {roles.map(role => (
        <button key={role.id} className="role-card" onClick={() => setEditing(role)}>
          <span className="role-card-text">
            <span className="role-card-name">{role.name}</span>
            {describeRole(role).map(line => <span key={line} className="role-card-meta">{line}</span>)}
          </span>
          <IconChevronRight size={18} />
        </button>
      ))}
      <div style={{ height: 20 }} />

      {(creating || editing) && (
        <RoleModal
          role={editing}
          options={options}
          onSave={handleSave}
          onDelete={handleDelete}
          onClose={close}
        />
      )}
    </>
  );
}

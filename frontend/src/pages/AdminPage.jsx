import { useState, useEffect } from 'react';
import { useSearchParams } from 'react-router-dom';
import { api } from '../api/client';
import TabBar from '../components/TabBar';
import { useDelayedLoadingText } from '../hooks/useDelayedLoadingText';
import { IconPlus, IconUserPlus } from '@tabler/icons-react';
import CreateUserModal from '../components/admin/CreateUserModal';
import UsersTab from '../components/admin/UsersTab';
import DeadlinesTab from '../components/admin/DeadlinesTab';
import ProcessesTab from '../components/admin/ProcessesTab';
import RolesTab from '../components/admin/RolesTab';
import RemindModal from '../components/admin/RemindModal';
import UserRolesModal from '../components/admin/UserRolesModal';

let adminCache = null;

// Tabs and what the line under the title says on each.
const SUBTITLES = {
  users: 'Керування користувачами',
  deadlines: 'Запити й терміни, що спливають',
  processes: 'Схеми бізнес-процесів',
  roles: 'Доступи за ролями',
};

export default function AdminPage() {
  const [users, setUsers] = useState(adminCache?.users ?? []);
  const [dueObjects, setDueObjects] = useState(adminCache?.dueObjects ?? []);
  const [deadlineRequests, setDeadlineRequests] = useState(adminCache?.deadlineRequests ?? []);
  const [roles, setRoles] = useState(adminCache?.roles ?? []);
  const [rolesUser, setRolesUser] = useState(null);
  const [me, setMe] = useState(null);
  const [loading, setLoading] = useState(!adminCache);
  const [error, setError] = useState(null);
  const showLoadingText = useDelayedLoadingText(loading);
  // In the address, so that coming back from a process map opens the same tab.
  const [params, setParams] = useSearchParams();
  const tab = params.get('tab') in SUBTITLES ? params.get('tab') : 'users';
  const setTab = next => setParams({ tab: next }, { replace: true });
  const [userModalOpen, setUserModalOpen] = useState(false);
  const [creatingRole, setCreatingRole] = useState(false);
  const [remindItem, setRemindItem] = useState(null);
  const [remindedIds, setRemindedIds] = useState(() => new Set());

  // Reloaded on every tab change: the «Ролі» tab may have changed names or holders.
  useEffect(() => { loadData(); }, [tab]);

  async function loadData() {
    try {
      const [usrs, meData, due, requests, roleList] = await Promise.all([
        api.getAdminUsers(),
        api.getMe(),
        api.getDueObjects(),
        api.getDeadlineRequests(),
        api.getRoles(),
      ]);
      setUsers(usrs);
      setMe(meData);
      setDueObjects(due);
      setDeadlineRequests(requests);
      setRoles(roleList);
      adminCache = { users: usrs, dueObjects: due, deadlineRequests: requests, roles: roleList };
    } catch (err) {
      if (!adminCache) setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  async function handleToggleActive(userId) {
    try {
      await api.toggleUserActive(userId);
      await loadData();
    } catch (err) {
      alert(err.message);
    }
  }

  async function handleCreateUser(payload) {
    await api.createUser(payload);
    setUserModalOpen(false);
    await loadData();
  }

  async function handleSaveUserRoles(userId, roleIds) {
    await api.setUserRoles(userId, roleIds);
    setRolesUser(null);
    await loadData();
  }

  async function handleSendReminder(userIds) {
    await api.remindAboutDeadline(remindItem.deal_id, userIds);
    setRemindedIds(prev => new Set(prev).add(remindItem.deal_id));
    setRemindItem(null);
  }

  if (loading) return <div className="loading">{showLoadingText ? 'Завантаження...' : ''}</div>;
  if (error) return <div className="error">{error}</div>;

  return (
    <div className="page">
      <div className="tbar">
        <div style={{ flex: 1 }}>
          <h1>Адміністрування</h1>
          <div className="tbar-s">{SUBTITLES[tab]}</div>
        </div>
        {tab === 'users' && (
          <button className="ib" title="Додати користувача" onClick={() => setUserModalOpen(true)}>
            <IconUserPlus size={18} />
          </button>
        )}
        {tab === 'roles' && (
          <button className="ib" title="Нова роль" onClick={() => setCreatingRole(true)}>
            <IconPlus size={18} />
          </button>
        )}
      </div>

      <div className="seg seg--four" role="tablist">
        <button
          role="tab"
          aria-selected={tab === 'users'}
          className={`seg-btn${tab === 'users' ? ' on' : ''}`}
          onClick={() => setTab('users')}
        >
          Користувачі
        </button>
        <button
          role="tab"
          aria-selected={tab === 'deadlines'}
          className={`seg-btn${tab === 'deadlines' ? ' on' : ''}`}
          onClick={() => setTab('deadlines')}
        >
          Терміни <span className="seg-count">{deadlineRequests.length + dueObjects.length}</span>
        </button>
        <button
          role="tab"
          aria-selected={tab === 'processes'}
          className={`seg-btn${tab === 'processes' ? ' on' : ''}`}
          onClick={() => setTab('processes')}
        >
          Процеси
        </button>
        <button
          role="tab"
          aria-selected={tab === 'roles'}
          className={`seg-btn${tab === 'roles' ? ' on' : ''}`}
          onClick={() => setTab('roles')}
        >
          Ролі
        </button>
      </div>

      <div className="sc">
        {tab === 'users' && (
          <UsersTab
            users={users}
            roles={roles}
            currentUserId={me?.id}
            onToggleActive={handleToggleActive}
            onEditRoles={setRolesUser}
          />
        )}
        {tab === 'deadlines' && (
          <DeadlinesTab
            requests={deadlineRequests}
            items={dueObjects}
            remindedIds={remindedIds}
            onRemind={setRemindItem}
            onRequestDecided={loadData}
          />
        )}
        {tab === 'processes' && <ProcessesTab />}
        {tab === 'roles' && <RolesTab creating={creatingRole} onCreatingDone={() => setCreatingRole(false)} />}
      </div>

      <TabBar active="admin" isAdmin />

      {userModalOpen && (
        <CreateUserModal onCreate={handleCreateUser} onClose={() => setUserModalOpen(false)} />
      )}
      {rolesUser && (
        <UserRolesModal
          user={rolesUser}
          roles={roles}
          onSave={handleSaveUserRoles}
          onClose={() => setRolesUser(null)}
        />
      )}
      {remindItem && (
        <RemindModal
          item={remindItem}
          users={users}
          onSend={handleSendReminder}
          onClose={() => setRemindItem(null)}
        />
      )}
    </div>
  );
}

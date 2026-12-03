import { useState, useEffect } from 'react';
import { api } from '../api/client';
import TabBar from '../components/TabBar';
import { useDelayedLoadingText } from '../hooks/useDelayedLoadingText';
import { IconUserPlus } from '@tabler/icons-react';
import CreateUserModal from '../components/admin/CreateUserModal';
import UsersTab from '../components/admin/UsersTab';
import DeadlinesTab from '../components/admin/DeadlinesTab';
import RemindModal from '../components/admin/RemindModal';

let adminCache = null;

export default function AdminPage() {
  const [users, setUsers] = useState(adminCache?.users ?? []);
  const [dueObjects, setDueObjects] = useState(adminCache?.dueObjects ?? []);
  const [deadlineRequests, setDeadlineRequests] = useState(adminCache?.deadlineRequests ?? []);
  const [me, setMe] = useState(null);
  const [loading, setLoading] = useState(!adminCache);
  const [error, setError] = useState(null);
  const showLoadingText = useDelayedLoadingText(loading);
  const [tab, setTab] = useState('users'); // 'users' | 'deadlines'
  const [userModalOpen, setUserModalOpen] = useState(false);
  const [remindItem, setRemindItem] = useState(null);
  const [remindedIds, setRemindedIds] = useState(() => new Set());

  useEffect(() => { loadData(); }, []);

  async function loadData() {
    try {
      const [usrs, meData, due, requests] = await Promise.all([
        api.getAdminUsers(),
        api.getMe(),
        api.getDueObjects(),
        api.getDeadlineRequests(),
      ]);
      setUsers(usrs);
      setMe(meData);
      setDueObjects(due);
      setDeadlineRequests(requests);
      adminCache = { users: usrs, dueObjects: due, deadlineRequests: requests };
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
          <div className="tbar-s">{tab === 'users' ? 'Керування користувачами' : 'Запити й терміни, що спливають'}</div>
        </div>
        {tab === 'users' && (
          <button className="ib" title="Додати користувача" onClick={() => setUserModalOpen(true)}>
            <IconUserPlus size={18} />
          </button>
        )}
      </div>

      <div className="seg" role="tablist">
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
      </div>

      <div className="sc">
        {tab === 'users' && (
          <UsersTab users={users} currentUserId={me?.id} onToggleActive={handleToggleActive} />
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
      </div>

      <TabBar active="admin" isAdmin />

      {userModalOpen && (
        <CreateUserModal onCreate={handleCreateUser} onClose={() => setUserModalOpen(false)} />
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

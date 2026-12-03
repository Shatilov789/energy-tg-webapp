import { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import { api } from '../api/client';
import TabBar from '../components/TabBar';
import { useDelayedLoadingText } from '../hooks/useDelayedLoadingText';
import {
  IconAlertCircle,
  IconAt,
  IconBell,
  IconBellOff,
  IconCalendar,
  IconCalendarEvent,
  IconChecks,
  IconMessageCircle,
} from '@tabler/icons-react';

// Notifications that lead to a message in a stage chat.
const STAGE_MESSAGE = {
  icon: IconMessageCircle,
  bgColor: 'rgba(59,139,235,.12)',
  color: 'var(--acc2)',
  actionLabel: 'Переглянути',
  actionColor: 'var(--acc2)',
  unreadCls: 'ni-unread-info',
  dotColor: 'var(--acc2)',
};

const TYPE_CONFIG = {
  reminder: {
    icon: IconAlertCircle,
    bgColor: 'rgba(231,76,60,.12)',
    color: 'var(--err)',
    actionLabel: 'Відкрити',
    actionColor: 'var(--err)',
    unreadCls: 'ni-unread-error',
    dotColor: 'var(--err)',
  },
  deadline_overdue: {
    icon: IconCalendar,
    bgColor: 'var(--crit-soft)',
    color: 'var(--crit-ink)',
    actionLabel: 'Відкрити',
    actionColor: 'var(--crit-ink)',
    unreadCls: 'ni-unread-error',
    dotColor: 'var(--crit-ink)',
  },
  deadline_soon: {
    icon: IconCalendar,
    bgColor: 'var(--status)',
    color: 'var(--note-ink)',
    actionLabel: 'Відкрити',
    actionColor: 'var(--note-ink)',
    unreadCls: 'ni-unread-error',
    dotColor: 'var(--status-dot)',
  },
  deadline_request: { ...STAGE_MESSAGE, icon: IconCalendarEvent, actionLabel: 'Розглянути' },
  deadline_request_decided: { ...STAGE_MESSAGE, icon: IconCalendarEvent, actionLabel: 'Відкрити' },
  stage_reply: STAGE_MESSAGE,
  stage_mention: { ...STAGE_MESSAGE, icon: IconAt },
};

// Mirrors ACTION_TYPES on the backend: they stay in «Активні» until the action is taken
// (a deadline request until an admin decides it), whatever is opened or marked.
const ACTION_TYPES = new Set(['deadline_request']);

const DEFAULT_TYPE = {
  icon: IconBell,
  bgColor: 'var(--s2)',
  color: 'var(--mu)',
  actionLabel: null,
  actionColor: null,
  unreadCls: '',
  dotColor: 'var(--mu)',
};

let notificationsCache = null;
let notifUserCache = null;

/** Where a notification leads: its object, opened on its stage and message when it has them.
 * `n` marks the notification as read once the object opens (DealPage).
 * The Telegram push button builds the same link (backend notification_path). */
function notificationLink(n) {
  if (!n.deal_id) return '/';
  const params = new URLSearchParams();
  if (n.progress_id) params.set('stage', n.progress_id);
  if (n.progress_id && n.message_id) params.set('message', n.message_id);
  params.set('n', n.id);
  const query = params.toString();
  return `/deals/${n.deal_id}${query ? `?${query}` : ''}`;
}

export default function NotificationsPage() {
  const navigate = useNavigate();
  const [notifications, setNotifications] = useState(notificationsCache ?? []);
  const [user, setUser] = useState(notifUserCache ?? null);
  const [loading, setLoading] = useState(!notificationsCache);
  const [tab, setTab] = useState('active'); // 'active' (unread) | 'read'
  const showLoadingText = useDelayedLoadingText(loading);
  const isAdmin = user?.role === 'admin';

  useEffect(() => { load(); }, []);

  async function load() {
    try {
      const [data, me] = await Promise.all([api.getNotifications(), api.getMe().catch(() => null)]);
      setNotifications(data);
      notificationsCache = data;
      setUser(me);
      notifUserCache = me;
    } catch (err) {
      console.error(err);
    } finally {
      setLoading(false);
    }
  }

  // Moves notifications to «Прочитані» here and in the cache the page opens with next time.
  function setRead(isMarked) {
    setNotifications(prev => {
      const next = prev.map(n => (isMarked(n) && !ACTION_TYPES.has(n.type) ? { ...n, is_read: true } : n));
      notificationsCache = next;
      return next;
    });
  }

  async function markAllRead() {
    try {
      await api.markAllRead();
      setRead(() => true);
    } catch {}
  }

  async function markRead(id) {
    try {
      await api.markRead(id);
      setRead(n => n.id === id);
    } catch {}
  }

  // The object marks it as read on the server (the `n` in the link); the list follows at once.
  function open(n) {
    setRead(item => item.id === n.id);
    navigate(notificationLink(n));
  }

  function formatTime(dateStr) {
    const d = new Date(dateStr);
    const now = new Date();
    const diffMs = now - d;
    const diffDays = Math.floor(diffMs / (1000 * 60 * 60 * 24));

    if (diffDays === 0) {
      return `Сьогодні о ${d.toLocaleTimeString('uk-UA', { hour: '2-digit', minute: '2-digit' })}`;
    }
    if (diffDays === 1) {
      return `Вчора о ${d.toLocaleTimeString('uk-UA', { hour: '2-digit', minute: '2-digit' })}`;
    }
    if (diffDays < 7) {
      return `${diffDays} дн. тому`;
    }
    return d.toLocaleDateString('uk-UA');
  }

  if (loading) return <div className="loading">{showLoadingText ? 'Завантаження...' : ''}</div>;

  const activeList = notifications.filter(n => !n.is_read);
  const readList = notifications.filter(n => n.is_read);
  const unread = activeList.length;
  const shown = tab === 'active' ? activeList : readList;

  return (
    <div className="page">
      <div className="tbar">
        <div style={{ flex: 1 }}>
          <h1>Сповіщення</h1>
          {unread > 0 && (
            <div className="tbar-s">{unread} непрочитаних</div>
          )}
        </div>
        {unread > 0 && (
          <button className="ib" onClick={markAllRead} title="Прочитати всі">
            <IconChecks size={18} />
          </button>
        )}
      </div>

      <div className="seg" role="tablist">
        <button
          role="tab"
          aria-selected={tab === 'active'}
          className={`seg-btn${tab === 'active' ? ' on' : ''}`}
          onClick={() => setTab('active')}
        >
          Активні <span className="seg-count">{activeList.length}</span>
        </button>
        <button
          role="tab"
          aria-selected={tab === 'read'}
          className={`seg-btn${tab === 'read' ? ' on' : ''}`}
          onClick={() => setTab('read')}
        >
          Прочитані <span className="seg-count">{readList.length}</span>
        </button>
      </div>

      <div className="sc">
        {shown.length === 0 ? (
          <div className="empty-state">
            <IconBellOff size={40} />
            {tab === 'active' ? 'Нових сповіщень немає' : 'Прочитаних сповіщень поки немає'}
          </div>
        ) : (
          shown.map(n => {
            const cfg = TYPE_CONFIG[n.type] || DEFAULT_TYPE;
            const IconComp = cfg.icon;
            return (
              <div
                key={n.id}
                className={`notif-item ${!n.is_read ? cfg.unreadCls : ''}`}
              >
                <div className="ni-icon" style={{ background: cfg.bgColor, color: cfg.color }}>
                  <IconComp size={18} />
                </div>
                <div style={{ flex: 1, minWidth: 0 }}>
                  <div className="ni-t">
                    {n.title || 'Сповіщення'}
                    {!n.is_read && (
                      <span className="ni-dot" style={{ background: cfg.dotColor }} />
                    )}
                  </div>
                  <div className="ni-tx">{n.message}</div>
                  {(cfg.actionLabel || !n.is_read) && (
                    <div className="ni-actions">
                      {cfg.actionLabel && (
                        <button
                          className="ni-action"
                          style={{ background: cfg.actionColor }}
                          onClick={() => open(n)}
                        >
                          {cfg.actionLabel}
                        </button>
                      )}
                      {!n.is_read && !ACTION_TYPES.has(n.type) && (
                        <button
                          className="ni-mark-read"
                          onClick={() => markRead(n.id)}
                        >
                          Прочитано
                        </button>
                      )}
                    </div>
                  )}
                  <div className="ni-time">{formatTime(n.created_at)}</div>
                </div>
              </div>
            );
          })
        )}
      </div>

      <TabBar active="notifications" unreadCount={unread} isAdmin={isAdmin} />
    </div>
  );
}

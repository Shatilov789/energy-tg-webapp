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
  stage_reply: STAGE_MESSAGE,
  stage_mention: { ...STAGE_MESSAGE, icon: IconAt },
};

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
 * The Telegram push button builds the same link (backend notification_path). */
function notificationLink(n) {
  if (!n.deal_id) return '/';
  const params = new URLSearchParams();
  if (n.progress_id) params.set('stage', n.progress_id);
  if (n.progress_id && n.message_id) params.set('message', n.message_id);
  const query = params.toString();
  return `/deals/${n.deal_id}${query ? `?${query}` : ''}`;
}

export default function NotificationsPage() {
  const navigate = useNavigate();
  const [notifications, setNotifications] = useState(notificationsCache ?? []);
  const [user, setUser] = useState(notifUserCache ?? null);
  const [loading, setLoading] = useState(!notificationsCache);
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

  async function markAllRead() {
    try {
      await api.markAllRead();
      setNotifications(prev => prev.map(n => ({ ...n, is_read: true })));
    } catch {}
  }

  async function markRead(id) {
    try {
      await api.markRead(id);
      setNotifications(prev => prev.map(n => n.id === id ? { ...n, is_read: true } : n));
    } catch {}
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

  const unread = notifications.filter(n => !n.is_read).length;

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

      <div className="sc">
        {notifications.length === 0 ? (
          <div className="empty-state">
            <IconBellOff size={40} />
            Сповіщень поки немає
          </div>
        ) : (
          notifications.map(n => {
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
                          onClick={e => {
                            e.stopPropagation();
                            navigate(notificationLink(n));
                          }}
                        >
                          {cfg.actionLabel}
                        </button>
                      )}
                      {!n.is_read && (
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

import { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import { api } from '../api/client';
import { useDelayedLoadingText } from '../hooks/useDelayedLoadingText';
import { formatDate, daysSinceLabel } from '../utils/date';
import { IconClipboardOff, IconLock } from '@tabler/icons-react';
import TabBar from '../components/TabBar';
import CriticalityPill from '../components/CriticalityPill';
import { DEAL_STATUS_LABELS, getProcessIcon, getProcessTone } from '../processes';

// Last successful snapshot: returning to the page renders it at once,
// without a spinner, while a quiet refetch runs in the background.
let homeCache = null;

export default function HomePage() {
  const navigate = useNavigate();
  const [deals, setDeals] = useState(homeCache?.deals ?? []);
  const [unreadCount, setUnreadCount] = useState(homeCache?.unreadCount ?? 0);
  const [user, setUser] = useState(homeCache?.user ?? null);
  const [loading, setLoading] = useState(!homeCache);
  const [error, setError] = useState(null);
  const [homeTab, setHomeTab] = useState('active'); // 'active' | 'completed'
  const showLoadingText = useDelayedLoadingText(loading);

  useEffect(() => { loadData(); }, []);

  async function loadData() {
    try {
      const [dealsData, unread, me] = await Promise.all([
        api.getDeals(),
        api.getUnreadCount().catch(() => ({ count: 0 })),
        api.getMe().catch(() => null),
      ]);
      const unreadCountVal = unread.count || unread.unread_count || 0;
      setDeals(dealsData);
      setUnreadCount(unreadCountVal);
      setUser(me);
      homeCache = { deals: dealsData, unreadCount: unreadCountVal, user: me };
    } catch (err) {
      if (!homeCache) setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  function openDeal(deal) {
    navigate(`/deals/${deal.id}`);
  }

  if (loading) return <div className="loading">{showLoadingText ? 'Завантаження...' : ''}</div>;
  if (error) return <div className="error">{error}</div>;

  // The API sends critical objects first, then high, then normal; newest first within a level.
  const active = deals.filter(d => d.status === 'active');
  const completed = deals
    .filter(d => d.status !== 'active')
    .sort((a, b) => new Date(b.created_at) - new Date(a.created_at));

  const isAdmin = user?.role === 'admin';

  if (user && !user.has_access) {
    return (
      <div className="page">
        <div className="tbar"><h1>Обʼєкти</h1></div>
        <div className="sc">
          <div className="empty-state">
            <IconLock size={40} />
            У вас поки немає доступу. Зверніться до адміністратора, щоб отримати роль.
          </div>
        </div>
        <TabBar active="deals" unreadCount={unreadCount} isAdmin={isAdmin} canCreate={false} />
      </div>
    );
  }

  return (
    <div className="page">
      <div className="tbar">
        <div style={{ flex: 1 }}>
          <h1>Обʼєкти</h1>
          <div className="tbar-s">{active.length} в роботі</div>
        </div>
      </div>

      <div className="seg" role="tablist">
        <button
          role="tab"
          aria-selected={homeTab === 'active'}
          className={`seg-btn${homeTab === 'active' ? ' on' : ''}`}
          onClick={() => setHomeTab('active')}
        >
          В роботі <span className="seg-count">{active.length}</span>
        </button>
        <button
          role="tab"
          aria-selected={homeTab === 'completed'}
          className={`seg-btn${homeTab === 'completed' ? ' on' : ''}`}
          onClick={() => setHomeTab('completed')}
        >
          Завершені <span className="seg-count">{completed.length}</span>
        </button>
      </div>

      <div className="sc">
        {homeTab === 'active' && (
          active.length > 0
            ? active.map(d => renderDealCard(d))
            : (
              <div className="empty-state">
                <IconClipboardOff size={40} />
                Обʼєктів поки немає. Створіть перший!
              </div>
            )
        )}

        {homeTab === 'completed' && (
          completed.length > 0
            ? completed.map(d => renderDealCard(d, true))
            : (
              <div className="empty-state">
                <IconClipboardOff size={40} />
                Завершених обʼєктів поки немає
              </div>
            )
        )}
      </div>

      <TabBar active="deals" unreadCount={unreadCount} isAdmin={isAdmin} />
    </div>
  );

  function renderDealCard(deal, isComplete = false) {
    const ProcessIcon = getProcessIcon(deal.process_type);
    const progress = deal.progress_percent;
    return (
      <button className="obj-card" key={deal.id} onClick={() => openDeal(deal)}>
        <div className={`obj-icon tone-${getProcessTone(deal.process_type)}`}>
          <ProcessIcon size={22} />
        </div>
        <div className="obj-main">
          <div className="obj-top">
            <span className="obj-name">{deal.client_name}</span>
            {!isComplete && deal.criticality && deal.criticality !== 'normal' && (
              <CriticalityPill level={deal.criticality} />
            )}
            <span className="obj-age">{daysSinceLabel(deal.created_at)}</span>
          </div>
          <div className="obj-meta">
            {deal.process_type}
            {isComplete
              ? ` · ${DEAL_STATUS_LABELS[deal.status] || deal.status} · ${formatDate(deal.created_at)}`
              : deal.current_stage_code && ` · етап ${deal.current_stage_code}`}
          </div>
          {!isComplete && deal.current_stage_name && <div className="obj-stage">{deal.current_stage_name}</div>}
          {progress != null && (
            <div className="obj-progress-row">
              <div className="obj-progress-bar">
                <div className="obj-progress-fill" style={{ width: `${progress}%` }} />
              </div>
              <span className="obj-progress-val">{progress}%</span>
            </div>
          )}
        </div>
      </button>
    );
  }
}

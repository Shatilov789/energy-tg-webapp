import { useState, useEffect, useRef } from 'react';
import { useParams, useNavigate, useSearchParams } from 'react-router-dom';
import { api } from '../api/client';
import { useDelayedLoadingText } from '../hooks/useDelayedLoadingText';
import { useHorizontalSwipe } from '../hooks/useHorizontalSwipe';
import StageChat from '../components/deal/StageChat';
import DealLog from '../components/deal/DealLog';
import CriticalityPicker from '../components/deal/CriticalityPicker';
import DeadlineLine from '../components/deal/DeadlineLine';
import DeadlineRequestCard from '../components/DeadlineRequestCard';
import { DEAL_STATUS_LABELS, STAGE_STATUS_LABELS } from '../processes';
import { daysSinceLabel } from '../utils/date';
import { IconChevronLeft, IconChevronRight, IconCheck, IconX, IconGitBranch, IconBell } from '@tabler/icons-react';

// Which history card to open: a stage the last move just entered (so the person stays on their
// branch), else the first stage still in work, else the latest record.
function pickIndex(deal, activeBefore) {
  const active = deal.active_stages || [];
  const target = (activeBefore && active.find(s => !activeBefore.has(s.id))) || active[0];
  const index = target ? deal.history.findIndex(v => v.id === target.id) : -1;
  return index >= 0 ? index : Math.max(0, deal.history.length - 1);
}

export default function DealPage() {
  const { dealId } = useParams();
  const navigate = useNavigate();
  // A notification opens a given stage visit and message: /deals/:id?stage=<progress id>&message=<id>.
  const [searchParams, setSearchParams] = useSearchParams();
  const [focus, setFocus] = useState(null); // { progressId, messageId } taken from the link once
  const [deal, setDeal] = useState(null);
  const [loading, setLoading] = useState(true);
  const [viewIndex, setViewIndex] = useState(0);
  const [draft, setDraft] = useState({});
  const [saving, setSaving] = useState(false);
  // Keeps "Далі" disabled briefly after a move, so a double tap cannot complete the next stage too.
  const [cooldown, setCooldown] = useState(false);
  const [highlightId, setHighlightId] = useState(null);
  // Set synchronously: blocks a second click that arrives before React re-renders the disabled button.
  const advancingRef = useRef(false);
  const cooldownTimer = useRef(null);
  const showLoadingText = useDelayedLoadingText(loading);
  const bindSwipe = useHorizontalSwipe();

  // Who is looking: the chat puts this person's messages on the right.
  const [me, setMe] = useState(null);
  // The bell in the header shows a dot while there are unread notifications.
  const [unreadCount, setUnreadCount] = useState(0);
  const [tab, setTab] = useState('stages'); // 'stages' | 'log'

  useEffect(() => {
    const progressId = Number(searchParams.get('stage')) || null;
    const messageId = Number(searchParams.get('message')) || null;
    // n = the notification that led here (bell or Telegram push): opening it marks it as read.
    const notificationId = Number(searchParams.get('n')) || null;
    setFocus(progressId ? { progressId, messageId } : null);
    setTab('stages');
    // Count after marking, so the bell does not show the notification just opened.
    const marked = notificationId ? api.markRead(notificationId).catch(() => {}) : Promise.resolve();
    marked.then(() => api.getUnreadCount())
      .then(r => setUnreadCount(r.count ?? 0))
      .catch(() => setUnreadCount(0));
    // Drop the parameters, so a reload or "back" opens the object as usual.
    if (progressId || notificationId) setSearchParams({}, { replace: true });
    loadData(undefined, undefined, progressId);
  }, [dealId]);
  useEffect(() => { api.getMe().then(setMe).catch(() => setMe(null)); }, []);
  useEffect(() => () => clearTimeout(cooldownTimer.current), []);

  // Loads the deal and opens the stage in work (see pickIndex). The draft survives only if that
  // stage is the one the draft was typed for (keepDraftFor = its progress id).
  // `openProgressId` opens that visit instead (a link from a notification), if the deal has it.
  async function loadData(keepDraftFor, activeBefore, openProgressId) {
    try {
      const dealData = await api.getDeal(dealId);
      const linked = openProgressId ? dealData.history.findIndex(v => v.id === openProgressId) : -1;
      const index = linked >= 0 ? linked : pickIndex(dealData, activeBefore);
      const opened = dealData.history[index];
      setDeal(dealData);
      setViewIndex(index);
      if (keepDraftFor === undefined || opened?.id !== keepDraftFor) {
        setDraft({});
      }
      return opened;
    } catch (err) {
      console.error(err);
      return null;
    } finally {
      setLoading(false);
    }
  }

  if (loading) return <div className="loading">{showLoadingText ? 'Завантаження...' : ''}</div>;
  if (!deal) return <div className="error">Обʼєкт не знайдено</div>;

  const history = deal.history;
  const totalVisits = history.length;
  const visit = history[Math.min(viewIndex, totalVisits - 1)];
  const isActive = visit?.status === 'in_progress';
  const isDealActive = deal.status === 'active';
  const activeStages = isDealActive ? deal.active_stages || [] : [];

  function openStage(progressId) {
    goTo(history.findIndex(v => v.id === progressId));
  }

  // A stage event in the log opens that stage on «Етапи».
  function openStageFromLog(progressId) {
    setTab('stages');
    openStage(progressId);
  }

  function goTo(i) {
    if (i < 0 || i >= totalVisits) return;
    setViewIndex(i);
    setDraft({});
  }
  function goPrev() { goTo(viewIndex - 1); }
  function goNext() { goTo(viewIndex + 1); }

  async function handleAdvance() {
    if (visit.is_decision && draft.decision === undefined) {
      alert(`Оберіть: ${visit.yes_label || 'Так'} / ${visit.no_label || 'Ні'}`);
      return;
    }
    if (advancingRef.current) return;
    advancingRef.current = true;
    setSaving(true);
    try {
      await api.advanceDeal(dealId, {
        progress_id: visit.id,
        decision: draft.decision ?? null,
      });
      const activeBefore = new Set(deal.active_stages.map(s => s.id));
      const opened = await loadData(undefined, activeBefore);
      setHighlightId(opened?.status === 'in_progress' ? opened.id : null);
      setCooldown(true);
      clearTimeout(cooldownTimer.current);
      cooldownTimer.current = setTimeout(() => setCooldown(false), 1000);
    } catch (err) {
      // E.g. the stage was already completed in another tab: explain, then show where the deal is now.
      alert(err.message);
      await loadData(visit.id);
    } finally {
      advancingRef.current = false;
      setSaving(false);
    }
  }

  // The deadline and its open request change together (a request, an approval); the rest stays.
  function applyDeadline(updated) {
    setDeal(prev => ({
      ...prev,
      due_date: updated.due_date,
      pending_deadline_request: updated.pending_deadline_request,
    }));
  }

  async function reloadDeadline() {
    try {
      applyDeadline(await api.getDeal(deal.id));
    } catch (err) {
      alert(err.message);
    }
  }

  const processLabel = deal.process_type;
  const dealState = isDealActive
    ? `${processLabel} · в роботі ${daysSinceLabel(deal.created_at)}`
    : `${processLabel} · ${DEAL_STATUS_LABELS[deal.status]}`;
  const dealSub = [deal.client_phone, dealState].filter(Boolean).join(' · ');
  const showAction = tab === 'stages' && visit && isActive && isDealActive;

  return (
    <div className="page" {...(tab === 'stages' ? bindSwipe(goPrev, goNext) : {})}>
      <header className="deal-hdr">
        <button className="btn-bk" onClick={() => navigate('/')} aria-label="Назад">
          <IconChevronLeft size={20} />
        </button>
        <div className="deal-hdr-main">
          <div className="deal-hdr-title">{deal.client_name}</div>
          <div className="deal-hdr-sub">{dealSub}</div>
          <DeadlineLine
            deal={deal}
            isAdmin={me?.role === 'admin'}
            onChanged={applyDeadline}
          />
          <CriticalityPicker deal={deal} onChanged={updated => setDeal(prev => ({ ...prev, criticality: updated.criticality }))} />
        </div>
        <button className="deal-hdr-btn" onClick={() => navigate('/notifications')} aria-label="Сповіщення">
          <IconBell size={20} />
          {unreadCount > 0 && <span className="deal-hdr-dot"><span className="sr-only">{unreadCount} непрочитаних</span></span>}
        </button>
      </header>

      {isDealActive && deal.pending_deadline_request && (
        <div className="deal-req-wrap">
          <DeadlineRequestCard
            request={deal.pending_deadline_request}
            isAdmin={me?.role === 'admin'}
            onDecided={reloadDeadline}
          />
        </div>
      )}

      <div className="seg" role="tablist">
        <button
          role="tab"
          aria-selected={tab === 'stages'}
          className={`seg-btn${tab === 'stages' ? ' on' : ''}`}
          onClick={() => setTab('stages')}
        >
          Етапи
        </button>
        <button
          role="tab"
          aria-selected={tab === 'log'}
          className={`seg-btn${tab === 'log' ? ' on' : ''}`}
          onClick={() => setTab('log')}
        >
          Лог
        </button>
      </div>

      {tab === 'log' ? (
        <div className="sc deal-sc">
          <DealLog dealId={deal.id} criticality={deal.criticality} dueDate={deal.due_date} onOpenStage={openStageFromLog} />
        </div>
      ) : (
        <div className="sc deal-sc">
          {totalVisits === 0 && <div className="empty-state">Етапів поки немає</div>}

          {visit && (activeStages.length > 1 || (!isActive && activeStages.length > 0)) && (
            <div className="stage-banner">
              {isActive ? (
                <div className="stage-banner-title">У роботі паралельно:</div>
              ) : (
                <div className="stage-banner-title">
                  Обʼєкт ще не завершено: у роботі {activeStages.length > 1 ? 'етапи' : 'етап'}:
                </div>
              )}
              <div className="stage-banner-list">
                {activeStages.map(s => (
                  <button
                    key={s.id}
                    className={`stage-chip${s.id === visit.id ? ' stage-chip--current' : ''}`}
                    onClick={() => openStage(s.id)}
                    disabled={s.id === visit.id}
                  >
                    {s.stage_code}: {s.stage_name}
                  </button>
                ))}
              </div>
              {!isActive && activeStages.length === 1 && (
                <button className="btn-s stage-banner-go" onClick={() => openStage(activeStages[0].id)}>
                  Перейти до етапу
                </button>
              )}
            </div>
          )}

          {visit && (
            <div
              key={visit.id}
              className={`qcard${visit.id === highlightId ? ' qcard--new' : ''}`}
              onAnimationEnd={() => setHighlightId(null)}
            >
              <section className="stage-card">
                <div className="stage-card-top">
                  <span className={`stage-pill stage-pill--${visit.status}`}>
                    <span className="stage-pill-dot" />
                    Етап {visit.stage_code} · {STAGE_STATUS_LABELS[visit.status]?.toLowerCase()}
                  </span>
                  {visit.role_owner && <span className="stage-role">Відповідальний: {visit.role_owner}</span>}
                </div>
                <h1 className="stage-title">
                  {visit.is_decision && <IconGitBranch size={18} className="stage-title-icon" />}
                  {visit.stage_name}
                </h1>
                {visit.decision !== null && (
                  <div className="stage-decision">
                    Рішення: {visit.decision ? (visit.yes_label || 'Так') : (visit.no_label || 'Ні')}
                  </div>
                )}
                {totalVisits > 1 && (
                  <div className="stage-nav">
                    <button className="stage-nav-btn" onClick={goPrev} disabled={viewIndex <= 0} aria-label="Попередній етап">
                      <IconChevronLeft size={18} />
                    </button>
                    <span className="stage-nav-counter">Запис {viewIndex + 1} з {totalVisits}</span>
                    <button className="stage-nav-btn" onClick={goNext} disabled={viewIndex >= totalVisits - 1} aria-label="Наступний етап">
                      <IconChevronRight size={18} />
                    </button>
                  </div>
                )}
              </section>

              <StageChat
                dealId={deal.id}
                progressId={visit.id}
                currentUserId={me?.id}
                isAdmin={me?.role === 'admin'}
                initialCount={visit.comments?.length ?? 0}
                defaultOpen={(isActive && isDealActive) || focus?.progressId === visit.id}
                focusMessageId={focus?.progressId === visit.id ? focus.messageId : null}
                onFocused={() => setFocus(null)}
              />
            </div>
          )}
        </div>
      )}

      {showAction && (
        <div className="deal-actions">
          {visit.is_decision && (
            <div className="dec-row">
              <button
                className={`dec-btn dec-btn--yes${draft.decision === true ? ' on' : ''}`}
                onClick={() => setDraft(d => ({ ...d, decision: true }))}
                aria-pressed={draft.decision === true}
              >
                <IconCheck size={18} /> {visit.yes_label || 'Так'}
              </button>
              <button
                className={`dec-btn dec-btn--no${draft.decision === false ? ' on' : ''}`}
                onClick={() => setDraft(d => ({ ...d, decision: false }))}
                aria-pressed={draft.decision === false}
              >
                <IconX size={18} /> {visit.no_label || 'Ні'}
              </button>
            </div>
          )}
          <button className="btn-p" onClick={handleAdvance} disabled={saving || cooldown}>
            <IconCheck size={20} stroke={2.6} /> {saving ? 'Збереження...' : 'Етап виконано · далі'}
          </button>
        </div>
      )}
    </div>
  );
}

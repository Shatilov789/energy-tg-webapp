import { useEffect, useState } from 'react';
import {
  IconCheck,
  IconCircleX,
  IconFlag,
  IconGitBranch,
  IconListDetails,
  IconPlus,
} from '@tabler/icons-react';
import { api } from '../../api/client';
import { useDelayedLoadingText } from '../../hooks/useDelayedLoadingText';

// The look of each event kind: DESIGN.md, «Лог обʼєкта».
const KIND_ICON = {
  created: { icon: IconPlus, tone: 'muted' },
  stage_done: { icon: IconCheck, tone: 'done' },
  decision: { icon: IconGitBranch, tone: 'done' },
  completed: { icon: IconFlag, tone: 'finish' },
  closed: { icon: IconCircleX, tone: 'closed' },
};

function stageTitle(e) {
  return `Етап ${e.stage_code} «${e.stage_name}»`;
}

function eventText(e) {
  switch (e.kind) {
    case 'created': return 'Створено обʼєкт';
    case 'stage_done':
      return e.decision_label
        ? `${stageTitle(e)} — рішення: ${e.decision_label}`
        : `${stageTitle(e)} — виконано`;
    case 'completed': return 'Обʼєкт завершено';
    case 'closed': return e.stage_name ? `Обʼєкт закрито: ${e.stage_name}` : 'Обʼєкт закрито';
    default: return '';
  }
}

function formatMoment(iso) {
  const d = new Date(iso);
  const sameYear = d.getFullYear() === new Date().getFullYear();
  const date = d.toLocaleDateString('uk-UA', sameYear
    ? { day: '2-digit', month: '2-digit' }
    : { day: '2-digit', month: '2-digit', year: 'numeric' });
  const time = d.toLocaleTimeString('uk-UA', { hour: '2-digit', minute: '2-digit' });
  return `${date} ${time}`;
}

/** The object log: key events oldest first; a stage event opens that stage. Read only. */
export default function DealLog({ dealId, onOpenStage }) {
  const [events, setEvents] = useState(null);
  const [failed, setFailed] = useState(false);
  const showLoadingText = useDelayedLoadingText(events === null && !failed);

  useEffect(() => {
    api.getDealLog(dealId).then(setEvents).catch(() => setFailed(true));
  }, [dealId]);

  if (failed) return <div className="empty-state">Не вдалося завантажити лог</div>;
  if (events === null) return <div className="loading">{showLoadingText ? 'Завантаження...' : ''}</div>;
  if (events.length === 0) {
    return (
      <div className="empty-state">
        <IconListDetails size={40} />
        Подій поки немає
      </div>
    );
  }

  return (
    <ol className="deal-log">
      {events.map((e, index) => {
        const look = KIND_ICON[e.kind === 'stage_done' && e.decision_label ? 'decision' : e.kind];
        const Icon = look.icon;
        const meta = [formatMoment(e.at), e.user_name].filter(Boolean).join(' · ');
        const body = (
          <>
            <span className={`deal-log-icon deal-log-icon--${look.tone}`}><Icon size={16} /></span>
            <span className="deal-log-main">
              <span className="deal-log-text">{eventText(e)}</span>
              <span className="deal-log-meta">{meta}</span>
            </span>
          </>
        );
        return (
          <li key={index} className="deal-log-row">
            {e.progress_id ? (
              <button className="deal-log-item" onClick={() => onOpenStage(e.progress_id)}>{body}</button>
            ) : (
              <div className="deal-log-item">{body}</div>
            )}
          </li>
        );
      })}
    </ol>
  );
}

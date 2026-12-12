import { IconX } from '@tabler/icons-react';
import { transitionLabel } from './layout';

const ENDS = { completed: 'Обʼєкт завершено', closed: 'Обʼєкт закрито' };

/** The selected stage of a process map: its role, where objects come from and where they go next. */
export default function StageInfo({ graph, stageKey, onOpen, onClose }) {
  const stageOf = key => graph.stages.find(s => s.key === key);
  const stage = stageOf(stageKey);
  const before = graph.transitions.filter(t => t.target === stageKey);
  const after = graph.transitions.filter(t => t.source === stageKey);

  function links(transitions, end) {
    return transitions.map(t => {
      const other = stageOf(t[end]);
      const label = transitionLabel(t);
      return (
        <button key={`${t.source}-${t.kind}-${t.target}`} className="pinfo-link" onClick={() => onOpen(other.key)}>
          {label && <span className={`pinfo-tag pinfo-tag--${t.kind}`}>{label}</span>}
          <span>{other.code} · {other.name}</span>
        </button>
      );
    });
  }

  return (
    <section className="pinfo" aria-label="Етап">
      <div className="pinfo-head">
        <div className="pinfo-role">{stage.code} · {stage.role}</div>
        <button className="pinfo-close" onClick={onClose} aria-label="Закрити"><IconX size={18} /></button>
      </div>
      <h2 className="pinfo-name">{stage.name}</h2>
      <div className="pinfo-label">Звідки</div>
      {before.length ? links(before, 'source') : <div className="pinfo-empty">Початок процесу</div>}
      <div className="pinfo-label">Далі</div>
      {stage.ends ? <div className="pinfo-empty">{ENDS[stage.ends]}</div> : links(after, 'target')}
    </section>
  );
}

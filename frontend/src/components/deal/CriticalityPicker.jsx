import { useEffect, useRef, useState } from 'react';
import { IconCheck, IconChevronDown } from '@tabler/icons-react';
import { api } from '../../api/client';
import { CRITICALITY_LEVELS } from '../../criticality';
import CriticalityPill from '../CriticalityPill';

/** The criticality pill in the object header; on an active object a tap opens a small menu under it. */
export default function CriticalityPicker({ deal, onChanged }) {
  const [open, setOpen] = useState(false);
  const [saving, setSaving] = useState(false);
  const rootRef = useRef(null);
  const level = deal.criticality || 'normal';

  // A tap anywhere outside the menu closes it.
  useEffect(() => {
    if (!open) return undefined;
    function onPointerDown(e) {
      if (!rootRef.current?.contains(e.target)) setOpen(false);
    }
    document.addEventListener('pointerdown', onPointerDown);
    return () => document.removeEventListener('pointerdown', onPointerDown);
  }, [open]);

  if (deal.status !== 'active') {
    return level === 'normal' ? null : <div className="deal-hdr-crit"><CriticalityPill level={level} /></div>;
  }

  async function choose(value) {
    if (value === level) {
      setOpen(false);
      return;
    }
    setSaving(true);
    try {
      onChanged(await api.setDealCriticality(deal.id, value));
      setOpen(false);
    } catch (err) {
      alert(err.message);
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="crit-picker" ref={rootRef}>
      <button
        className="deal-hdr-crit"
        onClick={() => setOpen(o => !o)}
        aria-haspopup="menu"
        aria-expanded={open}
        aria-label="Змінити критичність"
      >
        <CriticalityPill level={level}>
          <IconChevronDown size={12} stroke={3} />
        </CriticalityPill>
      </button>
      {open && (
        <div className="crit-menu" role="menu">
          {CRITICALITY_LEVELS.map(({ value, label }) => (
            <button
              key={value}
              role="menuitemradio"
              aria-checked={value === level}
              className={`crit-menu-item${value === level ? ' on' : ''}`}
              onClick={() => choose(value)}
              disabled={saving}
            >
              <span className={`crit-dot crit-dot--${value}`} />
              <span className="crit-menu-label">{label}</span>
              {value === level && <IconCheck size={16} />}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

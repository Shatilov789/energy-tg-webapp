import { IconAt } from '@tabler/icons-react';
import { fullName } from './mentions';

/** Colleagues offered after "@" (DESIGN.md, «Упоминание @»). Hidden when nothing matches. */
export default function MentionList({ users, onPick }) {
  if (users.length === 0) return null;
  return (
    <div className="mention-list" role="listbox" aria-label="Згадати працівника">
      {users.map(user => (
        <button
          key={user.id}
          type="button"
          role="option"
          aria-selected="false"
          className="mention-item"
          // mousedown, not click: the field must keep focus (and its caret) while picking.
          onMouseDown={e => { e.preventDefault(); onPick(user); }}
        >
          <IconAt size={16} className="mention-item-icon" />
          {fullName(user)}
        </button>
      ))}
    </div>
  );
}

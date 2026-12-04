import { useEffect, useRef, useState } from 'react';
import { IconFileText, IconPaperclip, IconPhoto } from '@tabler/icons-react';

/**
 * The paperclip in the chat input and its small menu above it: «Фото» or «Документ»
 * (DESIGN.md, «Фото в переписці»). A tap outside closes the menu.
 */
export default function AttachMenu({ disabled, photosDisabled, documentsDisabled, onPhotos, onDocuments }) {
  const [open, setOpen] = useState(false);
  const rootRef = useRef(null);

  useEffect(() => {
    if (!open) return undefined;
    function onPointerDown(e) {
      if (!rootRef.current?.contains(e.target)) setOpen(false);
    }
    document.addEventListener('pointerdown', onPointerDown);
    return () => document.removeEventListener('pointerdown', onPointerDown);
  }, [open]);

  function choose(action) {
    setOpen(false);
    action();
  }

  return (
    <div className="chat-attach-wrap" ref={rootRef}>
      <button
        type="button"
        className="chat-attach"
        onClick={() => setOpen(o => !o)}
        disabled={disabled}
        aria-haspopup="menu"
        aria-expanded={open}
        aria-label="Прикріпити файл"
      >
        <IconPaperclip size={20} />
      </button>
      {open && (
        <div className="crit-menu chat-attach-menu" role="menu">
          <button role="menuitem" className="crit-menu-item" onClick={() => choose(onPhotos)} disabled={photosDisabled}>
            <IconPhoto size={18} className="chat-attach-menu-icon" />
            <span className="crit-menu-label">Фото</span>
          </button>
          <button
            role="menuitem"
            className="crit-menu-item"
            onClick={() => choose(onDocuments)}
            disabled={documentsDisabled}
          >
            <IconFileText size={18} className="chat-attach-menu-icon" />
            <span className="crit-menu-label">Документ</span>
          </button>
        </div>
      )}
    </div>
  );
}

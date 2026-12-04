import { useRef, useState } from 'react';
import { createPortal } from 'react-dom';

/**
 * «Видалити …?» for a stage photo or document: title → hint → «Скасувати» / «Видалити».
 * onConfirm may fail: its message shows in the window, which stays open.
 * Rendered into <body> so no chat or page styles clip it; sits above the photo viewer.
 */
export default function ConfirmDeleteModal({ title, hint, onCancel, onConfirm }) {
  const [deleting, setDeleting] = useState(false);
  const [error, setError] = useState(null);
  const pressStartedOnBackdrop = useRef(false);

  async function confirm() {
    setDeleting(true);
    setError(null);
    try {
      await onConfirm();
    } catch (err) {
      setError(err.message);
      setDeleting(false);
    }
  }

  return createPortal(
    <div
      className="comment-overlay confirm-delete"
      onMouseDown={e => { pressStartedOnBackdrop.current = e.target === e.currentTarget; }}
      onClick={e => { if (pressStartedOnBackdrop.current && e.target === e.currentTarget) onCancel(); }}
    >
      <div className="comment-modal">
        <h3>{title}</h3>
        <div className="deadline-hint">{hint}</div>
        {error && <div className="chat-note chat-note--error confirm-delete-error">{error}</div>}
        <div style={{ display: 'flex', gap: 8, marginTop: 16 }}>
          <button className="btn-s" style={{ flex: 1 }} onClick={onCancel}>Скасувати</button>
          <button className="btn-p btn-p--danger" style={{ flex: 1 }} onClick={confirm} disabled={deleting}>
            {deleting ? 'Видалення...' : 'Видалити'}
          </button>
        </div>
      </div>
    </div>,
    document.body,
  );
}

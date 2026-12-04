import { useEffect, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { IconChevronLeft, IconChevronRight, IconTrash, IconX } from '@tabler/icons-react';
import { useHorizontalSwipe } from '../../hooks/useHorizontalSwipe';
import { usePhotoUrl } from './photos';

function ConfirmDelete({ onCancel, onConfirm }) {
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

  return (
    <div
      className="comment-overlay photo-viewer-confirm"
      onMouseDown={e => { pressStartedOnBackdrop.current = e.target === e.currentTarget; }}
      onClick={e => { if (pressStartedOnBackdrop.current && e.target === e.currentTarget) onCancel(); }}
    >
      <div className="comment-modal">
        <h3>Видалити фото?</h3>
        <div className="deadline-hint">Фото зникне з переписки для всіх</div>
        {error && <div className="chat-note chat-note--error photo-viewer-error">{error}</div>}
        <div style={{ display: 'flex', gap: 8, marginTop: 16 }}>
          <button className="btn-s" style={{ flex: 1 }} onClick={onCancel}>Скасувати</button>
          <button className="btn-p btn-p--danger" style={{ flex: 1 }} onClick={confirm} disabled={deleting}>
            {deleting ? 'Видалення...' : 'Видалити'}
          </button>
        </div>
      </div>
    </div>
  );
}

function ViewerImage({ photo }) {
  const full = usePhotoUrl(photo.id);
  // The thumbnail is already loaded in the chat: show it until the full photo arrives.
  const thumb = usePhotoUrl(photo.id, { thumb: true });
  const src = full.url ?? thumb.url;
  if (full.failed) return <div className="photo-viewer-missing">Фото видалено або недоступне</div>;
  return src ? <img className="photo-viewer-img" src={src} alt="" /> : null;
}

/**
 * The photos of one message on the whole screen: swipe or arrows between them, Esc closes.
 * canDelete(photo) shows the bin; onDelete(photo) deletes it (the parent updates `photos`).
 * Rendered into <body> so no chat or page styles clip it.
 */
export default function PhotoViewer({ photos, startIndex = 0, caption, canDelete, onDelete, onClose }) {
  const [index, setIndex] = useState(startIndex);
  const [confirming, setConfirming] = useState(false);
  const bindSwipe = useHorizontalSwipe();
  const count = photos.length;
  const current = photos[Math.min(index, count - 1)];

  function go(step) {
    setIndex(i => (i + step + count) % count);
  }

  useEffect(() => {
    function onKey(e) {
      if (confirming) return;
      if (e.key === 'Escape') onClose();
      if (e.key === 'ArrowLeft' && count > 1) go(-1);
      if (e.key === 'ArrowRight' && count > 1) go(1);
    }
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [confirming, count]);

  // The last photo deleted: nothing left to show.
  useEffect(() => {
    if (count === 0) onClose();
  }, [count]);

  if (!current) return null;

  async function deleteCurrent() {
    await onDelete(current);
    setConfirming(false);
    setIndex(i => Math.max(0, Math.min(i, count - 2)));
  }

  const swipe = count > 1 ? bindSwipe(() => go(-1), () => go(1)) : {};

  return createPortal(
    <div
      className="photo-viewer"
      // Touches stay here: the stage page behind swipes between stages on the same gestures.
      onTouchStart={e => { e.stopPropagation(); swipe.onTouchStart?.(e); }}
      onTouchEnd={e => { e.stopPropagation(); swipe.onTouchEnd?.(e); }}
    >
      <div className="photo-viewer-top">
        <span className="photo-viewer-count">{count > 1 ? `${Math.min(index, count - 1) + 1} / ${count}` : ''}</span>
        {canDelete(current) && (
          <button className="photo-viewer-btn" onClick={() => setConfirming(true)} aria-label="Видалити фото">
            <IconTrash size={22} />
          </button>
        )}
        <button className="photo-viewer-btn" onClick={onClose} aria-label="Закрити">
          <IconX size={24} />
        </button>
      </div>

      <div className="photo-viewer-stage">
        <ViewerImage key={current.id} photo={current} />
        {count > 1 && (
          <>
            <button className="photo-viewer-btn photo-viewer-prev" onClick={() => go(-1)} aria-label="Попереднє фото">
              <IconChevronLeft size={26} />
            </button>
            <button className="photo-viewer-btn photo-viewer-next" onClick={() => go(1)} aria-label="Наступне фото">
              <IconChevronRight size={26} />
            </button>
          </>
        )}
      </div>

      {caption && <div className="photo-viewer-caption">{caption}</div>}

      {confirming && <ConfirmDelete onCancel={() => setConfirming(false)} onConfirm={deleteCurrent} />}
    </div>,
    document.body,
  );
}

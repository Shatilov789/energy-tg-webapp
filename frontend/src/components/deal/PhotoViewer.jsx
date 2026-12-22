import { useEffect, useState } from 'react';
import { createPortal } from 'react-dom';
import { IconChevronLeft, IconChevronRight, IconDownload, IconTrash, IconX } from '@tabler/icons-react';
import { useHorizontalSwipe } from '../../hooks/useHorizontalSwipe';
import { useTimedText } from '../../hooks/useTimedText';
import ConfirmDeleteModal from './ConfirmDeleteModal';
import { usePhotoUrl } from './photos';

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
 * onDownload(photo, onStarted) saves it to the device, onStarted(text) says so in place of the caption;
 * canDelete(photo) shows the bin; onDelete(photo) deletes it
 * (the parent updates `photos`). Rendered into <body> so no chat or page styles clip it.
 */
export default function PhotoViewer({ photos, startIndex = 0, caption, onDownload, canDelete, onDelete, onClose }) {
  const [index, setIndex] = useState(startIndex);
  const [confirming, setConfirming] = useState(false);
  const [downloading, setDownloading] = useState(false);
  const [downloadError, setDownloadError] = useState(null);
  const [downloadNotice, showDownloadNotice] = useTimedText();
  const bindSwipe = useHorizontalSwipe();
  const count = photos.length;
  const current = photos[Math.min(index, count - 1)];

  function go(step) {
    setIndex(i => (i + step + count) % count);
    showDownloadNotice(null);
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

  async function downloadCurrent() {
    setDownloading(true);
    setDownloadError(null);
    showDownloadNotice(null);
    try {
      await onDownload(current, showDownloadNotice);
    } catch (err) {
      setDownloadError(err.message);
    } finally {
      setDownloading(false);
    }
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
        <button
          className="photo-viewer-btn"
          onClick={downloadCurrent}
          disabled={downloading}
          aria-label="Завантажити фото"
        >
          <IconDownload size={22} />
        </button>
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

      {downloadError
        ? <div className="photo-viewer-caption photo-viewer-caption--error">{downloadError}</div>
        : downloadNotice
          ? <div className="photo-viewer-caption photo-viewer-caption--notice" role="status">{downloadNotice}</div>
          : caption && <div className="photo-viewer-caption">{caption}</div>}

      {confirming && (
        <ConfirmDeleteModal
          title="Видалити фото?"
          hint="Фото зникне з переписки для всіх"
          onCancel={() => setConfirming(false)}
          onConfirm={deleteCurrent}
        />
      )}
    </div>,
    document.body,
  );
}

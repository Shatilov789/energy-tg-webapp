import { IconDownload, IconTrash } from '@tabler/icons-react';
import { documentIcon, formatSize } from './documents';

/**
 * A document in a chat bubble (DESIGN.md, «Документи в переписці»): a tap downloads it;
 * the bin (`canDelete`: its sender or an admin) asks to delete it.
 */
export default function DocumentCard({ document, downloading, canDelete, onDownload, onDelete }) {
  const Icon = documentIcon(document.extension);
  return (
    <div className="chat-doc">
      <button type="button" className="chat-doc-main" onClick={onDownload} disabled={downloading}>
        <span className="chat-doc-icon"><Icon size={20} /></span>
        <span className="chat-doc-text">
          <span className="chat-doc-name">{document.file_name}</span>
          <span className="chat-doc-meta">
            {downloading ? 'Завантаження…' : `${document.extension.toUpperCase()} · ${formatSize(document.size_bytes)}`}
          </span>
        </span>
        <span className="chat-doc-btn" aria-hidden="true"><IconDownload size={18} /></span>
      </button>
      {canDelete && (
        <button type="button" className="chat-doc-btn" onClick={onDelete} aria-label="Видалити документ">
          <IconTrash size={18} />
        </button>
      )}
    </div>
  );
}

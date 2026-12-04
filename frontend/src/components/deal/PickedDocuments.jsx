import { IconX } from '@tabler/icons-react';
import { documentIcon, fileExtension, formatSize } from './documents';

/** Documents picked for the next chat message, under the picked photos; each can be taken out again. */
export default function PickedDocuments({ items, onRemove }) {
  if (items.length === 0) return null;
  return (
    <div className="chat-picked-docs">
      {items.map(({ key, file }) => {
        const Icon = documentIcon(fileExtension(file.name));
        return (
          <div key={key} className="chat-picked-doc">
            <Icon size={18} className="chat-picked-doc-icon" />
            <span className="chat-picked-doc-name">{file.name}</span>
            <span className="chat-picked-doc-size">{formatSize(file.size)}</span>
            <button
              type="button"
              className="chat-picked-remove chat-picked-doc-remove"
              onClick={() => onRemove(key)}
              aria-label="Прибрати документ"
            >
              <span className="chat-picked-remove-dot"><IconX size={12} /></span>
            </button>
          </div>
        );
      })}
    </div>
  );
}

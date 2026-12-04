import { useState } from 'react';
import { IconPhoto, IconX } from '@tabler/icons-react';

function PickedPhoto({ item, onRemove }) {
  // HEIC on Android: the browser cannot show it, the server will convert it.
  const [broken, setBroken] = useState(false);
  return (
    <div className="chat-picked-item">
      {broken
        ? <IconPhoto size={22} />
        : <img src={item.preview} alt="" onError={() => setBroken(true)} />}
      <button type="button" className="chat-picked-remove" onClick={onRemove} aria-label="Прибрати фото">
        <span className="chat-picked-remove-dot"><IconX size={12} /></span>
      </button>
    </div>
  );
}

/** Photos picked for the next chat message, above the input; each can be taken out again. */
export default function PickedPhotos({ items, onRemove }) {
  if (items.length === 0) return null;
  return (
    <div className="chat-picked">
      {items.map(item => <PickedPhoto key={item.key} item={item} onRemove={() => onRemove(item.key)} />)}
    </div>
  );
}

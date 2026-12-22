import { IconPhotoOff } from '@tabler/icons-react';
import { usePhotoUrl } from './photos';

// One photo keeps its proportions; several make a grid of squares (DESIGN.md, «Фото в переписці»).
function columns(count) {
  if (count === 1) return 1;
  return count === 2 || count === 4 ? 2 : 3;
}

function PhotoTile({ photo, single, onOpen }) {
  const { url, failed } = usePhotoUrl(photo.id, { thumb: true });
  // A single photo reserves its real proportions, so the bubble does not jump when it loads.
  const style = single ? { aspectRatio: `${photo.width} / ${photo.height}` } : undefined;
  return (
    <button
      type="button"
      className={`chat-photo${failed ? ' chat-photo--missing' : ''}`}
      style={style}
      onClick={onOpen}
      aria-label="Відкрити фото"
    >
      {url && <img src={url} alt="" />}
      {failed && <IconPhotoOff size={22} />}
    </button>
  );
}

/** The photos of one chat message; a tap opens the full-screen viewer at that photo. */
export default function PhotoGrid({ photos, onOpen }) {
  const cols = columns(photos.length);
  return (
    // The tap belongs to the photo, not to picking the message for a reply.
    <div className={`chat-photos chat-photos--${cols}`} onClick={e => e.stopPropagation()}>
      {photos.map((photo, index) => (
        <PhotoTile key={photo.id} photo={photo} single={cols === 1} onOpen={() => onOpen(index)} />
      ))}
    </div>
  );
}

import { useRef } from 'react';

const THRESHOLD = 4;

/** Scroll a container by dragging it with the mouse. Touch already scrolls by itself. */
export function useDragScroll(ref) {
  const drag = useRef(null);

  function onPointerDown(event) {
    if (event.pointerType !== 'mouse' || event.button !== 0) return;
    const { scrollLeft, scrollTop } = ref.current;
    drag.current = { x: event.clientX, y: event.clientY, scrollLeft, scrollTop, moved: false };
  }

  function onPointerMove(event) {
    const start = drag.current;
    if (!start) return;
    // The button was let go outside the container.
    if (!(event.buttons & 1)) {
      drag.current = null;
      return;
    }
    const dx = event.clientX - start.x;
    const dy = event.clientY - start.y;
    if (!start.moved && Math.abs(dx) + Math.abs(dy) < THRESHOLD) return;
    start.moved = true;
    ref.current.scrollLeft = start.scrollLeft - dx;
    ref.current.scrollTop = start.scrollTop - dy;
  }

  // The click that ends a drag must not press what is under the pointer.
  function onClickCapture(event) {
    if (drag.current?.moved) event.stopPropagation();
    drag.current = null;
  }

  return { onPointerDown, onPointerMove, onClickCapture };
}

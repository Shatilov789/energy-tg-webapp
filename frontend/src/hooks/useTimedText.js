import { useEffect, useRef, useState } from 'react';

const SHOW_MS = 8000;

/** A short message that disappears by itself: [text, show(text)]; show(null) hides it at once. */
export function useTimedText() {
  const [text, setText] = useState(null);
  const timer = useRef(null);

  useEffect(() => () => clearTimeout(timer.current), []);

  function show(next) {
    clearTimeout(timer.current);
    setText(next);
    if (next) timer.current = setTimeout(() => setText(null), SHOW_MS);
  }

  return [text, show];
}

import { useState } from 'react';
import { insertMention, matchColleagues, mentionQueryAt, mentionedIds } from './mentions';

/**
 * @ mentions for one text field: tracks the "@query" being typed, offers matching colleagues,
 * inserts the picked one and remembers whom the field mentions.
 * `setValue` is the field's own state setter; `inputRef` points at its textarea.
 */
export default function useMentionInput({ value, setValue, inputRef, colleagues }) {
  const [picked, setPicked] = useState([]);
  const [query, setQuery] = useState(null); // { start, query } while an "@..." is being typed

  function handleChange(event) {
    setValue(event.target.value);
    setQuery(mentionQueryAt(event.target.value, event.target.selectionStart));
  }

  function pick(user) {
    const input = inputRef.current;
    const caret = input?.selectionStart ?? value.length;
    const next = insertMention(value, query.start, caret, user);
    setValue(next.text);
    setPicked(list => [...list, user]);
    setQuery(null);
    // Put the caret after the inserted name once React has rendered the new text.
    requestAnimationFrame(() => {
      input?.focus();
      input?.setSelectionRange(next.caret, next.caret);
    });
  }

  function reset() {
    setPicked([]);
    setQuery(null);
  }

  return {
    matches: query ? matchColleagues(colleagues, query.query) : [],
    handleChange,
    pick,
    reset,
    close: () => setQuery(null),
    ids: () => mentionedIds(value, picked),
  };
}

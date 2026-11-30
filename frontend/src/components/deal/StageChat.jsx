import { useEffect, useRef, useState } from 'react';
import { IconMessageCircle, IconChevronDown, IconChevronUp, IconSend, IconPlus } from '@tabler/icons-react';
import { api } from '../../api/client';
import { formatShortDateTime } from '../../utils/date';

// How often an open chat asks for new messages. A persistent connection replaces this later (#36).
const POLL_MS = 4000;
const MAX_LENGTH = 2000;
// Show the character counter only when the limit gets close.
const COUNTER_FROM = 1800;
// Stick to the bottom on new messages only if the person has not scrolled up to read older ones.
const NEAR_BOTTOM_PX = 60;

function authorName(author) {
  if (!author) return 'Невідомий';
  return [author.first_name, author.last_name].filter(Boolean).join(' ');
}

/** Merge new messages into the list by id: polling and sending can return the same message. */
function mergeMessages(current, incoming) {
  const byId = new Map((current || []).map(m => [m.id, m]));
  incoming.forEach(m => byId.set(m.id, m));
  return [...byId.values()].sort((a, b) => a.id - b.id);
}

/**
 * Messages under one stage visit in one panel with the input: open on the stage in work,
 * collapsed to its header on others. Own messages sit on the right, others' on the left.
 * Stage comments are written in their own field above and highlighted in the thread.
 * The parent remounts it per visit (key), so state never leaks between stages.
 */
export default function StageChat({ dealId, progressId, currentUserId, initialCount = 0, defaultOpen = false }) {
  const [open, setOpen] = useState(defaultOpen);
  const [messages, setMessages] = useState(null); // null until the first load
  // Two drafts: the stage comment field above the chat and the chat input below.
  const [text, setText] = useState('');
  const [commentText, setCommentText] = useState('');
  const [sending, setSending] = useState(false);
  const [error, setError] = useState(null);
  const lastIdRef = useRef(null);
  // Set synchronously: a second tap before re-render must not send the message twice.
  const sendingRef = useRef(false);
  const stickToBottomRef = useRef(true);
  const listRef = useRef(null);

  function addMessages(incoming) {
    if (incoming.length === 0) {
      setMessages(prev => prev ?? []);
      return;
    }
    lastIdRef.current = Math.max(lastIdRef.current ?? 0, ...incoming.map(m => m.id));
    setMessages(prev => mergeMessages(prev, incoming));
  }

  // While open: load the thread, then poll for newer messages whenever the page is visible.
  useEffect(() => {
    if (!open) return undefined;
    let cancelled = false;

    async function fetchNew() {
      if (document.hidden) return;
      try {
        const fresh = await api.getStageMessages(dealId, progressId, lastIdRef.current);
        if (!cancelled) addMessages(fresh);
      } catch (err) {
        console.error(err);
      }
    }

    fetchNew();
    const timer = setInterval(fetchNew, POLL_MS);
    document.addEventListener('visibilitychange', fetchNew);
    return () => {
      cancelled = true;
      clearInterval(timer);
      document.removeEventListener('visibilitychange', fetchNew);
    };
  }, [open, dealId, progressId]);

  useEffect(() => {
    const list = listRef.current;
    if (list && stickToBottomRef.current) list.scrollTop = list.scrollHeight;
  }, [messages]);

  function handleScroll() {
    const list = listRef.current;
    stickToBottomRef.current = list.scrollHeight - list.scrollTop - list.clientHeight < NEAR_BOTTOM_PX;
  }

  async function handleSend(isComment) {
    const trimmed = (isComment ? commentText : text).trim();
    if (!trimmed || sendingRef.current) return;
    sendingRef.current = true;
    setSending(true);
    setError(null);
    try {
      const message = await api.postStageMessage(dealId, progressId, trimmed, isComment);
      stickToBottomRef.current = true;
      addMessages([message]);
      if (isComment) setCommentText(''); else setText('');
    } catch (err) {
      setError(err.message);
    } finally {
      sendingRef.current = false;
      setSending(false);
    }
  }

  const count = messages ? messages.length : initialCount;
  const title = count > 0 ? `Переписка · ${count}` : 'Переписка';

  return (
    <>
    {open && (
      <div className="chat-comment">
        <textarea
          className="chat-input"
          rows={2}
          maxLength={MAX_LENGTH}
          placeholder="Коментар до етапу"
          value={commentText}
          onChange={e => setCommentText(e.target.value)}
        />
        <button
          className="chat-send chat-send--comment"
          onClick={() => handleSend(true)}
          disabled={sending || !commentText.trim()}
          aria-label="Додати коментар"
        >
          <IconPlus size={18} />
        </button>
      </div>
    )}
    <div className="chat">
      <button className="chat-hdr" onClick={() => setOpen(o => !o)}>
        <IconMessageCircle size={15} /> {title}
        {open
          ? <IconChevronUp size={15} className="chat-hdr-chevron" />
          : <IconChevronDown size={15} className="chat-hdr-chevron" />}
      </button>

      {open && (
        <>
          <div className="chat-list" ref={listRef} onScroll={handleScroll}>
            {messages === null && <div className="chat-empty">Завантаження...</div>}
            {messages?.length === 0 && <div className="chat-empty">Повідомлень поки немає</div>}
            {messages?.map(m => {
              const mine = m.author?.id === currentUserId;
              return (
                <div
                  key={m.id}
                  className={`chat-msg${mine ? ' chat-msg--mine' : ''}${m.is_comment ? ' chat-msg--comment' : ''}`}
                >
                  <div className="chat-bubble">
                    {m.is_comment && <div className="chat-comment-label">Коментар</div>}
                    {!mine && <div className="chat-author">{authorName(m.author)}</div>}
                    {m.reply_to && (
                      <div className={`chat-quote${m.reply_to.is_comment ? ' chat-quote--comment' : ''}`}>
                        <span className="chat-quote-author">{authorName(m.reply_to.author)}</span>
                        {m.reply_to.text}
                      </div>
                    )}
                    <div className="chat-text">{m.text}</div>
                    <div className="chat-time">{formatShortDateTime(m.created_at)}</div>
                  </div>
                </div>
              );
            })}
          </div>

          <div className="chat-form">
            <textarea
              className="chat-input"
              rows={1}
              maxLength={MAX_LENGTH}
              placeholder="Повідомлення"
              value={text}
              onChange={e => setText(e.target.value)}
            />
            <button className="chat-send" onClick={() => handleSend(false)} disabled={sending || !text.trim()} aria-label="Надіслати">
              <IconSend size={16} />
            </button>
          </div>
          {Math.max(text.length, commentText.length) >= COUNTER_FROM && (
            <div className="chat-note">{Math.max(text.length, commentText.length)} / {MAX_LENGTH}</div>
          )}
          {error && <div className="chat-note chat-note--error">{error}</div>}
        </>
      )}
    </div>
    </>
  );
}

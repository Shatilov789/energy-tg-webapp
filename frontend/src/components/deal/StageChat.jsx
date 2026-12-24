import { useEffect, useRef, useState } from 'react';
import {
  IconMessageCircle, IconChevronDown, IconChevronUp, IconSend, IconPlus, IconArrowBackUp, IconX,
} from '@tabler/icons-react';
import { api } from '../../api/client';
import { useTimedText } from '../../hooks/useTimedText';
import { formatShortDateTime } from '../../utils/date';
import MentionList from './MentionList';
import { splitMentions } from './mentions';
import useMentionInput from './useMentionInput';
import PhotoGrid from './PhotoGrid';
import PhotoViewer from './PhotoViewer';
import PickedPhotos from './PickedPhotos';
import PickedDocuments from './PickedDocuments';
import DocumentCard from './DocumentCard';
import AttachMenu from './AttachMenu';
import ConfirmDeleteModal from './ConfirmDeleteModal';
import { MAX_PHOTOS, compressPhoto, dropPhotoUrls } from './photos';
import { DOCUMENT_ACCEPT, MAX_DOCUMENTS, documentProblem, filesLabel, messageSizeProblem } from './documents';
import { downloadFile } from './downloads';

// How often an open chat asks for new messages. A persistent connection replaces this later (#36).
const POLL_MS = 4000;
const MAX_LENGTH = 2000;
// Show the character counter only when the limit gets close.
const COUNTER_FROM = 1800;
// Stick to the bottom on new messages only if the person has not scrolled up to read older ones.
const NEAR_BOTTOM_PX = 60;
// How long the original message stays highlighted after a tap on its quote.
const HIGHLIGHT_MS = 1500;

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

let pickedKey = 0;

/**
 * Messages under one stage visit in one panel with the input: open on the stage in work,
 * collapsed to its header on others. Own messages sit on the right, others' on the left.
 * Stage comments are written in their own field above and highlighted in the thread.
 * A tap on any message picks it for a reply (sent from the chat input); a tap on a quote
 * scrolls to the original message.
 * Photos and documents go with a chat message (the paperclip menu; the text becomes their caption).
 * A tap on a photo opens the full-screen viewer, a tap on a document downloads it; their sender or
 * an admin (`isAdmin`) can delete them. After a delete the thread reloads: the server decides what
 * is left of the message and of the quotes of it.
 * `focusMessageId` (from a notification link) scrolls to that message and highlights it once
 * the thread loads, then `onFocused` is called.
 * The parent remounts it per visit (key), so state never leaks between stages.
 */
export default function StageChat({
  dealId, progressId, currentUserId, isAdmin = false, initialCount = 0, defaultOpen = false,
  focusMessageId = null, onFocused,
}) {
  const [open, setOpen] = useState(defaultOpen);
  const [messages, setMessages] = useState(null); // null until the first load
  // Two drafts: the stage comment field above the chat and the chat input below.
  const [text, setText] = useState('');
  const [commentText, setCommentText] = useState('');
  const [sending, setSending] = useState(false);
  const [error, setError] = useState(null);
  const [replyTo, setReplyTo] = useState(null);
  const [highlightId, setHighlightId] = useState(null);
  // Photos picked for the next chat message: { key, file, preview } (preview: an object URL).
  const [picked, setPicked] = useState([]);
  // Documents picked for the next chat message: { key, file }.
  const [pickedDocs, setPickedDocs] = useState([]);
  const [preparing, setPreparing] = useState(false);
  // The open full-screen viewer: which message and which of its photos.
  const [viewer, setViewer] = useState(null);
  // The document waiting for «Видалити документ?», and the one whose download link is on its way.
  const [docToDelete, setDocToDelete] = useState(null);
  const [downloadingDocId, setDownloadingDocId] = useState(null);
  const [downloadNotice, showDownloadNotice] = useTimedText();
  const fileInputRef = useRef(null);
  const docInputRef = useRef(null);
  const pickedRef = useRef(picked);
  pickedRef.current = picked;
  const lastIdRef = useRef(null);
  // Set synchronously: a second tap before re-render must not send the message twice.
  const sendingRef = useRef(false);
  const stickToBottomRef = useRef(true);
  const listRef = useRef(null);
  const inputRef = useRef(null);
  const commentRef = useRef(null);
  const highlightTimer = useRef(null);
  // Colleagues for @ mentions, loaded once the chat opens.
  const [colleagues, setColleagues] = useState([]);
  const chatMentions = useMentionInput({ value: text, setValue: setText, inputRef, colleagues });
  const commentMentions = useMentionInput({
    value: commentText, setValue: setCommentText, inputRef: commentRef, colleagues,
  });

  useEffect(() => {
    if (!open || colleagues.length > 0) return;
    api.getColleagues().then(setColleagues).catch(err => console.error(err));
  }, [open]);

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

  // After the first load: show the message a notification points at instead of the newest one.
  useEffect(() => {
    if (!focusMessageId || messages === null) return;
    if (flashMessage(focusMessageId)) stickToBottomRef.current = false;
    onFocused?.();
  }, [messages === null]);

  useEffect(() => () => {
    clearTimeout(highlightTimer.current);
    pickedRef.current.forEach(item => URL.revokeObjectURL(item.preview));
  }, []);

  function handleScroll() {
    const list = listRef.current;
    stickToBottomRef.current = list.scrollHeight - list.scrollTop - list.clientHeight < NEAR_BOTTOM_PX;
  }

  function pickForReply(message) {
    setReplyTo(message);
    inputRef.current?.focus();
  }

  function showOriginal(event, messageId) {
    event.stopPropagation(); // the tap belongs to the quote, not to picking this message for a reply
    flashMessage(messageId);
  }

  /** Scroll a message into view and highlight it briefly; false if it is not in the thread. */
  function flashMessage(messageId) {
    const target = listRef.current?.querySelector(`[data-msg-id="${messageId}"]`);
    if (!target) return false;
    target.scrollIntoView({ behavior: 'smooth', block: 'center' });
    setHighlightId(messageId);
    clearTimeout(highlightTimer.current);
    highlightTimer.current = setTimeout(() => setHighlightId(null), HIGHLIGHT_MS);
    return true;
  }

  async function handlePickPhotos(event) {
    const files = [...event.target.files];
    event.target.value = ''; // picking the same photo again must fire onChange again
    if (files.length === 0) return;
    const room = MAX_PHOTOS - picked.length;
    setError(files.length > room ? `Не більше ${MAX_PHOTOS} фото в одному повідомленні` : null);
    setPreparing(true);
    try {
      const prepared = await Promise.all(files.slice(0, Math.max(room, 0)).map(compressPhoto));
      setPicked(prev => [
        ...prev,
        ...prepared.map(file => ({ key: ++pickedKey, file, preview: URL.createObjectURL(file) })),
      ]);
    } finally {
      setPreparing(false);
    }
  }

  function handlePickDocuments(event) {
    const files = [...event.target.files];
    event.target.value = '';
    if (files.length === 0) return;
    const room = MAX_DOCUMENTS - pickedDocs.length;
    const problems = files.map(documentProblem).filter(Boolean);
    const good = files.filter(file => !documentProblem(file));
    setError(
      problems[0]
        ?? (good.length > room ? `Не більше ${MAX_DOCUMENTS} документів в одному повідомленні` : null),
    );
    setPickedDocs(prev => [
      ...prev,
      ...good.slice(0, Math.max(room, 0)).map(file => ({ key: ++pickedKey, file })),
    ]);
  }

  function removePicked(key) {
    setPicked(prev => {
      prev.filter(item => item.key === key).forEach(item => URL.revokeObjectURL(item.preview));
      return prev.filter(item => item.key !== key);
    });
  }

  function clearPicked() {
    picked.forEach(item => URL.revokeObjectURL(item.preview));
    setPicked([]);
    setPickedDocs([]);
  }

  /** The whole thread again, after a delete: a message may be gone, its quotes now say so. */
  async function reloadThread() {
    try {
      const fresh = await api.getStageMessages(dealId, progressId, null);
      if (fresh.length > 0) lastIdRef.current = Math.max(lastIdRef.current ?? 0, ...fresh.map(m => m.id));
      const byId = new Map(fresh.map(m => [m.id, m]));
      setMessages(fresh);
      // The reply bar shows what is left of the picked message.
      setReplyTo(prev => (prev ? byId.get(prev.id) ?? null : null));
      setViewer(prev => (prev && byId.has(prev.messageId) ? prev : null));
    } catch (err) {
      console.error(err);
    }
  }

  async function handleDeletePhoto(photo) {
    await api.deletePhoto(photo.id);
    dropPhotoUrls(photo.id);
    await reloadThread();
  }

  async function handleDeleteDocument(doc) {
    await api.deleteDocument(doc.id);
    setDocToDelete(null);
    await reloadThread();
  }

  async function handleDownloadDocument(doc) {
    setDownloadingDocId(doc.id);
    setError(null);
    showDownloadNotice(null);
    try {
      await downloadFile('documents', doc.id, showDownloadNotice);
    } catch (err) {
      setError(err.message);
    } finally {
      setDownloadingDocId(null);
    }
  }

  // A comment comes from the field above; a chat message (and so a reply) from the input below.
  async function handleSend(isComment) {
    const trimmed = (isComment ? commentText : text).trim();
    const mentions = isComment ? commentMentions : chatMentions;
    const photos = isComment ? [] : picked.map(item => item.file);
    const documents = isComment ? [] : pickedDocs.map(item => item.file);
    const hasFiles = photos.length > 0 || documents.length > 0;
    if ((!trimmed && !hasFiles) || sendingRef.current) return;
    const sizeProblem = messageSizeProblem([...photos, ...documents]);
    if (sizeProblem) {
      setError(sizeProblem);
      return;
    }
    sendingRef.current = true;
    setSending(true);
    setError(null);
    try {
      const fields = {
        text: trimmed,
        replyToId: isComment ? null : replyTo?.id,
        mentionedUserIds: mentions.ids(),
      };
      const message = hasFiles
        ? await api.postStageFiles(dealId, progressId, { ...fields, photos, documents })
        : await api.postStageMessage(dealId, progressId, { ...fields, isComment });
      stickToBottomRef.current = true;
      addMessages([message]);
      mentions.reset();
      if (isComment) {
        setCommentText('');
      } else {
        setText('');
        setReplyTo(null);
        clearPicked();
      }
    } catch (err) {
      setError(err.message);
    } finally {
      sendingRef.current = false;
      setSending(false);
    }
  }

  const count = messages ? messages.length : initialCount;
  const title = count > 0 ? `Переписка · ${count}` : 'Переписка';
  const draftLength = Math.max(text.length, commentText.length);
  const viewerMessage = viewer && messages?.find(m => m.id === viewer.messageId);
  const pickedCount = picked.length + pickedDocs.length;
  const sendingFiles = sending && pickedCount > 0;

  return (
    <>
      {open && (
        <div className="chat-comment">
          <textarea
            ref={commentRef}
            className="chat-input"
            rows={2}
            maxLength={MAX_LENGTH}
            placeholder="Коментар до етапу"
            value={commentText}
            onChange={commentMentions.handleChange}
            onBlur={commentMentions.close}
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
      {open && <MentionList users={commentMentions.matches} onPick={commentMentions.pick} />}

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
                // Comments always sit on the left with their author; only own chat messages go right.
                const mine = m.author?.id === currentUserId && !m.is_comment;
                const classes = [
                  'chat-msg',
                  mine && 'chat-msg--mine',
                  m.is_comment && 'chat-msg--comment',
                  m.id === replyTo?.id && 'chat-msg--picked',
                  m.id === highlightId && 'chat-msg--highlight',
                ].filter(Boolean).join(' ');
                return (
                  <div key={m.id} data-msg-id={m.id} className={classes}>
                    <div className="chat-bubble" onClick={() => pickForReply(m)} title="Відповісти">
                      {m.is_comment && <div className="chat-comment-label">Коментар</div>}
                      {!mine && <div className="chat-author">{authorName(m.author)}</div>}
                      {m.reply_to && (
                        <div
                          className={`chat-quote${m.reply_to.is_comment ? ' chat-quote--comment' : ''}`}
                          onClick={e => showOriginal(e, m.reply_to.id)}
                        >
                          <span className="chat-quote-author">{authorName(m.reply_to.author)}</span>
                          {m.reply_to.text}
                        </div>
                      )}
                      {m.photos?.length > 0 && (
                        <PhotoGrid photos={m.photos} onOpen={index => setViewer({ messageId: m.id, index })} />
                      )}
                      {m.documents?.length > 0 && (
                        // The tap belongs to the document, not to picking the message for a reply.
                        <div className="chat-docs" onClick={e => e.stopPropagation()}>
                          {m.documents.map(d => (
                            <DocumentCard
                              key={d.id}
                              document={d}
                              downloading={downloadingDocId === d.id}
                              canDelete={isAdmin || d.uploaded_by_id === currentUserId}
                              onDownload={() => handleDownloadDocument(d)}
                              onDelete={() => setDocToDelete(d)}
                            />
                          ))}
                        </div>
                      )}
                      {m.text && (
                        <div className="chat-text">
                          {splitMentions(m.text, m.mentions).map((part, i) => (part.user ? (
                            <span
                              key={i}
                              className={`chat-mention${part.user.id === currentUserId ? ' chat-mention--me' : ''}`}
                            >
                              {part.text}
                            </span>
                          ) : part.text))}
                        </div>
                      )}
                      <div className="chat-time">{formatShortDateTime(m.created_at)}</div>
                    </div>
                  </div>
                );
              })}
            </div>

            {replyTo && (
              <div className={`chat-reply-bar${replyTo.is_comment ? ' chat-reply-bar--comment' : ''}`}>
                <IconArrowBackUp size={16} className="chat-reply-bar-icon" />
                <div className="chat-reply-bar-content">
                  <span className="chat-reply-bar-author">{authorName(replyTo.author)}</span>
                  {replyTo.text || filesLabel(replyTo.photos, replyTo.documents)}
                </div>
                <button className="chat-reply-cancel" onClick={() => setReplyTo(null)} aria-label="Скасувати відповідь">
                  <IconX size={16} />
                </button>
              </div>
            )}

            <MentionList users={chatMentions.matches} onPick={chatMentions.pick} />
            <PickedPhotos items={picked} onRemove={removePicked} />
            <PickedDocuments items={pickedDocs} onRemove={key => setPickedDocs(prev => prev.filter(d => d.key !== key))} />
            <div className="chat-form">
              <input
                ref={fileInputRef}
                type="file"
                accept="image/*"
                multiple
                hidden
                onChange={handlePickPhotos}
              />
              <input
                ref={docInputRef}
                type="file"
                accept={DOCUMENT_ACCEPT}
                multiple
                hidden
                onChange={handlePickDocuments}
              />
              <AttachMenu
                disabled={sending || preparing}
                photosDisabled={picked.length >= MAX_PHOTOS}
                documentsDisabled={pickedDocs.length >= MAX_DOCUMENTS}
                onPhotos={() => fileInputRef.current?.click()}
                onDocuments={() => docInputRef.current?.click()}
              />
              <textarea
                ref={inputRef}
                className="chat-input"
                rows={1}
                maxLength={MAX_LENGTH}
                placeholder={
                  sendingFiles ? 'Надсилання…'
                    : pickedCount > 0 ? 'Підпис'
                      : replyTo ? 'Відповідь' : 'Повідомлення'
                }
                value={text}
                onChange={chatMentions.handleChange}
                onBlur={chatMentions.close}
              />
              <button
                className="chat-send"
                onClick={() => handleSend(false)}
                disabled={sending || preparing || (!text.trim() && pickedCount === 0)}
                aria-label="Надіслати"
              >
                <IconSend size={16} />
              </button>
            </div>
            {draftLength >= COUNTER_FROM && <div className="chat-note">{draftLength} / {MAX_LENGTH}</div>}
            {error && <div className="chat-note chat-note--error">{error}</div>}
            {!error && downloadNotice && (
              <div className="chat-note chat-note--notice" role="status">{downloadNotice}</div>
            )}
          </>
        )}
      </div>

      {viewerMessage && (
        <PhotoViewer
          photos={viewerMessage.photos}
          startIndex={viewer.index}
          caption={`${authorName(viewerMessage.author)} · ${formatShortDateTime(viewerMessage.created_at)}`}
          onDownload={(photo, onStarted) => downloadFile('photos', photo.id, onStarted)}
          canDelete={photo => isAdmin || photo.uploaded_by_id === currentUserId}
          onDelete={handleDeletePhoto}
          onClose={() => setViewer(null)}
        />
      )}

      {docToDelete && (
        <ConfirmDeleteModal
          title="Видалити документ?"
          hint="Документ зникне з переписки для всіх"
          onCancel={() => setDocToDelete(null)}
          onConfirm={() => handleDeleteDocument(docToDelete)}
        />
      )}
    </>
  );
}

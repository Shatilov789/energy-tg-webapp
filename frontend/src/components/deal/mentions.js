/**
 * @ mentions in stage messages: finding the "@que" being typed, inserting "@Імʼя Прізвище",
 * and splitting a message text into plain parts and mentions for display.
 * The server gets the ids of mentioned users, never names parsed from the text.
 */

// How many colleagues the picker shows at once.
const MAX_MATCHES = 6;

export function fullName(user) {
  return [user.first_name, user.last_name].filter(Boolean).join(' ');
}

/** The "@query" right before the caret, or null: { start } is where "@" stands. */
export function mentionQueryAt(text, caret) {
  const match = /(^|\s)@([^\s@]*)$/.exec(text.slice(0, caret));
  if (!match) return null;
  return { start: caret - match[2].length - 1, query: match[2].toLowerCase() };
}

/** Colleagues whose first or last name starts with the query. */
export function matchColleagues(colleagues, query) {
  return colleagues
    .filter(u => [u.first_name, u.last_name].some(part => part?.toLowerCase().startsWith(query)))
    .slice(0, MAX_MATCHES);
}

/** Replace "@query" (from `start` to `caret`) with the user's mention; returns the new text and caret. */
export function insertMention(text, start, caret, user) {
  const mention = `@${fullName(user)} `;
  return { text: text.slice(0, start) + mention + text.slice(caret), caret: start + mention.length };
}

/** Ids of the picked users whose mention is still in the text (one may have been erased). */
export function mentionedIds(text, picked) {
  return [...new Set(picked.filter(u => text.includes(`@${fullName(u)}`)).map(u => u.id))];
}

/** Split a message into [{ text, user? }] parts; longer names first, so "@Іван Колега" beats "@Іван". */
export function splitMentions(text, users) {
  const named = (users || [])
    .map(user => ({ user, token: `@${fullName(user)}` }))
    .sort((a, b) => b.token.length - a.token.length);
  if (named.length === 0) return [{ text }];

  const parts = [];
  let plain = '';
  let i = 0;
  while (i < text.length) {
    const hit = text[i] === '@' && named.find(n => text.startsWith(n.token, i));
    if (hit) {
      if (plain) parts.push({ text: plain });
      parts.push({ text: hit.token, user: hit.user });
      plain = '';
      i += hit.token.length;
    } else {
      plain += text[i];
      i += 1;
    }
  }
  if (plain) parts.push({ text: plain });
  return parts;
}

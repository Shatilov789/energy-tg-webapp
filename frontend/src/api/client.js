/**
 * API client for Energy CRM backend.
 * In production: sends Telegram initData for auth.
 * In development: sends X-Dev-Telegram-Id header.
 */

const API_BASE = '/api';

function getAuthHeaders() {
  const tg = window.Telegram?.WebApp;
  if (tg?.initData) {
    return { 'X-Telegram-Init-Data': tg.initData };
  }
  // Outside Telegram, local development signs in as the seeded admin, or as another user.
  if (import.meta.env.DEV) {
    return { 'X-Dev-Telegram-Id': devTelegramId() };
  }
  return {};
}

// Development only: open the app with `?as=<telegram id>` to sign this browser tab in as that
// user, so two tabs can talk to each other. sessionStorage keeps the choice per tab.
function devTelegramId() {
  const asParam = new URLSearchParams(window.location.search).get('as');
  if (asParam) sessionStorage.setItem('devTelegramId', asParam);
  return sessionStorage.getItem('devTelegramId') ?? import.meta.env.VITE_DEV_TELEGRAM_ID ?? '123456789';
}

async function send(path, options = {}) {
  // A FormData body sets its own multipart Content-Type, boundary included.
  const isForm = options.body instanceof FormData;
  const res = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers: {
      ...(isForm ? {} : { 'Content-Type': 'application/json' }),
      ...getAuthHeaders(),
      ...options.headers,
    },
  });

  if (!res.ok) {
    // nginx refuses a too large request with a page of its own, not with JSON.
    const fallback = res.status === 413 ? 'Запит завеликий' : 'Не вдалося виконати запит';
    const error = await res.json().catch(() => ({ detail: fallback }));
    // Validation errors (422) carry a list of field problems instead of a message.
    throw new Error(typeof error.detail === 'string' ? error.detail : 'Перевірте правильність введених даних');
  }
  return res;
}

async function request(path, options = {}) {
  const res = await send(path, options);
  return res.status === 204 ? null : res.json();
}

/** A file behind auth (a stage photo): <img src> sends no auth header, so fetch it and show a blob URL. */
async function requestBlob(path) {
  const res = await send(path);
  return res.blob();
}

export const api = {
  // Auth
  getMe: () => request('/auth/me'),

  // Colleagues
  getColleagues: () => request('/users/'),

  // Notifications
  getNotifications: () => request('/notifications/'),
  getUnreadCount: () => request('/notifications/unread-count'),
  markRead: (id) => request(`/notifications/${id}/read`, { method: 'PATCH' }),
  markAllRead: () => request('/notifications/read-all', { method: 'PATCH' }),

  // Admin
  getAdminUsers: () => request('/admin/users'),
  createUser: (data) =>
    request('/admin/users', { method: 'POST', body: JSON.stringify(data) }),
  toggleUserActive: (userId) =>
    request(`/admin/users/${userId}/toggle-active`, { method: 'PATCH' }),
  setUserRoles: (userId, roleIds) =>
    request(`/admin/users/${userId}/roles`, { method: 'PUT', body: JSON.stringify({ role_ids: roleIds }) }),
  getRoles: () => request('/admin/roles'),
  getRoleOptions: () => request('/admin/roles/options'),
  createRole: (data) => request('/admin/roles', { method: 'POST', body: JSON.stringify(data) }),
  updateRole: (id, data) => request(`/admin/roles/${id}`, { method: 'PUT', body: JSON.stringify(data) }),
  deleteRole: (id) => request(`/admin/roles/${id}`, { method: 'DELETE' }),
  getProcessGraph: (name) => request(`/admin/processes/${encodeURIComponent(name)}`),
  getDueObjects: () => request('/admin/deadlines'),
  remindAboutDeadline: (dealId, userIds) =>
    request(`/admin/deadlines/${dealId}/remind`, { method: 'POST', body: JSON.stringify({ user_ids: userIds }) }),
  getDeadlineRequests: () => request('/admin/deadlines/requests'),
  decideDeadlineRequest: (requestId, approve, reason = null) =>
    request(`/admin/deadlines/requests/${requestId}/${approve ? 'approve' : 'decline'}`, {
      method: 'POST',
      ...(approve ? {} : { body: JSON.stringify({ reason }) }),
    }),

  // Deals
  getStages: (processType = 'СЕС') => request(`/deals/stages?process_type=${encodeURIComponent(processType)}`),
  getDeals: () => request('/deals/'),
  getDeal: (id) => request(`/deals/${id}`),
  getDealLog: (id) => request(`/deals/${id}/log`),
  createDeal: (data) => request('/deals/', { method: 'POST', body: JSON.stringify(data) }),
  setDealCriticality: (id, criticality) =>
    request(`/deals/${id}/criticality`, { method: 'PATCH', body: JSON.stringify({ criticality }) }),
  setDealDeadline: (id, dueDate) =>
    request(`/deals/${id}/deadline`, { method: 'PATCH', body: JSON.stringify({ due_date: dueDate }) }),
  requestDeadlineChange: (id, dueDate, reason) =>
    request(`/deals/${id}/deadline-requests`, { method: 'POST', body: JSON.stringify({ due_date: dueDate, reason }) }),
  advanceDeal: (id, data) => request(`/deals/${id}/advance`, { method: 'POST', body: JSON.stringify(data) }),

  // Stage messages
  getStageMessages: (dealId, progressId, afterId = null) =>
    request(`/deals/${dealId}/stages/${progressId}/messages${afterId ? `?after_id=${afterId}` : ''}`),
  postStageMessage: (dealId, progressId, { text, isComment = false, replyToId = null, mentionedUserIds = [] }) =>
    request(`/deals/${dealId}/stages/${progressId}/messages`, {
      method: 'POST',
      body: JSON.stringify({
        text, is_comment: isComment, reply_to_id: replyToId, mentioned_user_ids: mentionedUserIds,
      }),
    }),
  // A chat message with files: photos (already shrunk) and/or documents (sent as they are).
  postStageFiles: (dealId, progressId, {
    photos = [], documents = [], text = '', replyToId = null, mentionedUserIds = [],
  }) => {
    const form = new FormData();
    photos.forEach(file => form.append('photos', file));
    documents.forEach(file => form.append('documents', file));
    form.append('text', text);
    if (replyToId) form.append('reply_to_id', String(replyToId));
    mentionedUserIds.forEach(id => form.append('mentioned_user_ids', String(id)));
    return request(`/deals/${dealId}/stages/${progressId}/messages/files`, { method: 'POST', body: form });
  },

  // Stage photos and documents
  getPhotoBlob: (photoId, thumb = false) => requestBlob(`/photos/${photoId}${thumb ? '/thumb' : ''}`),
  deletePhoto: (photoId) => request(`/photos/${photoId}`, { method: 'DELETE' }),
  deleteDocument: (documentId) => request(`/documents/${documentId}`, { method: 'DELETE' }),
  // A short-lived link usable without auth headers: { url, file_name }. kind: 'photos' | 'documents'.
  getDownloadLink: (kind, fileId) => request(`/${kind}/${fileId}/download-link`, { method: 'POST' }),
};

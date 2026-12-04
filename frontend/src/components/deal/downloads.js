import { api } from '../../api/client';

/**
 * Download a stage photo or document straight to the device (DESIGN.md, «Завантаження файлів»).
 * kind: 'photos' | 'documents'.
 *
 * The server gives a short-lived link that works without our auth header, then:
 * - in Telegram 8.0+ — Telegram's own «Завантажити» dialog (WebApp.downloadFile, needs https);
 * - in an older Telegram — the link opens in the outside browser, which downloads the file;
 * - in a plain browser — the file downloads at once.
 */
export async function downloadFile(kind, fileId) {
  const { url, file_name: fileName } = await api.getDownloadLink(kind, fileId);
  const absolute = new URL(url, window.location.origin).href;
  const tg = window.Telegram?.WebApp;

  if (tg?.initData) {
    if (typeof tg.downloadFile === 'function' && tg.isVersionAtLeast?.('8.0')) {
      try {
        tg.downloadFile({ url: absolute, file_name: fileName });
        return;
      } catch (err) {
        // Telegram refuses some links (plain http while testing): the browser can still take it.
        console.error(err);
      }
    }
    tg.openLink(absolute);
    return;
  }

  const link = document.createElement('a');
  link.href = absolute;
  link.download = fileName;
  document.body.appendChild(link);
  link.click();
  link.remove();
}

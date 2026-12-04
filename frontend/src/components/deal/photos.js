import { useEffect, useState } from 'react';
import { api } from '../../api/client';

// Limits of the stage chat photos. A first guess that may change (#1); the server has its own
// (settings.max_photos_per_message, max_photo_mb) and is the one that decides.
export const MAX_PHOTOS = 10;
const MAX_SIDE = 1600;
const JPEG_QUALITY = 0.8;

/**
 * Shrink a phone photo before sending: a 3–8 MB camera shot becomes a few hundred KB.
 * A photo the browser cannot decode (HEIC on Android) goes as it is: the server converts it.
 */
export async function compressPhoto(file) {
  let bitmap;
  try {
    bitmap = await createImageBitmap(file, { imageOrientation: 'from-image' });
  } catch {
    return file;
  }
  const scale = Math.min(1, MAX_SIDE / Math.max(bitmap.width, bitmap.height));
  const canvas = document.createElement('canvas');
  canvas.width = Math.round(bitmap.width * scale);
  canvas.height = Math.round(bitmap.height * scale);
  const ctx = canvas.getContext('2d');
  // JPEG has no transparency: a transparent PNG goes on white, not black.
  ctx.fillStyle = '#fff';
  ctx.fillRect(0, 0, canvas.width, canvas.height);
  ctx.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
  bitmap.close();
  const blob = await new Promise(resolve => canvas.toBlob(resolve, 'image/jpeg', JPEG_QUALITY));
  if (!blob) return file;
  const name = `${file.name.replace(/\.[^.]+$/, '') || 'photo'}.jpg`;
  return new File([blob], name, { type: 'image/jpeg' });
}

/** What stands for a message's photos where there is no room for them (a quote). Mirrors the server. */
export function photosLabel(count) {
  if (count === 0) return 'Фото видалено';
  return count === 1 ? 'Фото' : `Фото (${count})`;
}

// Blob URLs of photos already loaded, so polling and re-renders never download a photo twice.
// Key: "<id>/thumb" or "<id>/full"; value: a promise of the URL.
const cache = new Map();

function loadPhotoUrl(photoId, thumb) {
  const key = `${photoId}/${thumb ? 'thumb' : 'full'}`;
  if (!cache.has(key)) {
    const promise = api.getPhotoBlob(photoId, thumb).then(blob => URL.createObjectURL(blob));
    // A failed load is not cached: the next render may try again.
    promise.catch(() => cache.delete(key));
    cache.set(key, promise);
  }
  return cache.get(key);
}

/** Forget a deleted photo's files. */
export function dropPhotoUrls(photoId) {
  ['thumb', 'full'].forEach(kind => {
    const key = `${photoId}/${kind}`;
    cache.get(key)?.then(url => URL.revokeObjectURL(url)).catch(() => {});
    cache.delete(key);
  });
}

/** A stage photo's blob URL: { url } once loaded, { failed: true } if it is gone or unreachable. */
export function usePhotoUrl(photoId, { thumb = false } = {}) {
  const [state, setState] = useState({ url: null, failed: false });

  useEffect(() => {
    let cancelled = false;
    setState({ url: null, failed: false });
    loadPhotoUrl(photoId, thumb)
      .then(url => { if (!cancelled) setState({ url, failed: false }); })
      .catch(() => { if (!cancelled) setState({ url: null, failed: true }); });
    return () => { cancelled = true; };
  }, [photoId, thumb]);

  return state;
}

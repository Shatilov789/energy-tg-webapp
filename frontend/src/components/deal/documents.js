import {
  IconFile, IconFileTypeCsv, IconFileTypeDoc, IconFileTypePdf, IconFileTypePpt, IconFileTypeTxt,
  IconFileTypeXls, IconFileTypeZip,
} from '@tabler/icons-react';

// Limits of the stage chat documents. A first guess that may change (#46); the server has its own
// (settings.max_documents_per_message, max_document_mb) and is the one that decides.
export const MAX_DOCUMENTS = 10;
const MAX_DOCUMENT_MB = 20;

// Icon per accepted type (DESIGN.md, «Документи в переписці»). Mirrors document_files.DOCUMENT_TYPES.
const ICONS = {
  pdf: IconFileTypePdf,
  doc: IconFileTypeDoc,
  docx: IconFileTypeDoc,
  odt: IconFileTypeDoc,
  rtf: IconFileTypeDoc,
  xls: IconFileTypeXls,
  xlsx: IconFileTypeXls,
  ods: IconFileTypeXls,
  ppt: IconFileTypePpt,
  pptx: IconFileTypePpt,
  odp: IconFileTypePpt,
  txt: IconFileTypeTxt,
  csv: IconFileTypeCsv,
  zip: IconFileTypeZip,
};

// For the file picker: only these types can be chosen.
export const DOCUMENT_ACCEPT = Object.keys(ICONS).map(ext => `.${ext}`).join(',');

export function fileExtension(name) {
  const dot = name.lastIndexOf('.');
  return dot > 0 ? name.slice(dot + 1).toLowerCase() : '';
}

export function documentIcon(extension) {
  return ICONS[extension] ?? IconFile;
}

/** "840 КБ", "1,2 МБ". */
export function formatSize(bytes) {
  if (bytes < 1024 * 1024) return `${Math.max(1, Math.round(bytes / 1024))} КБ`;
  return `${(bytes / (1024 * 1024)).toFixed(1).replace('.', ',')} МБ`;
}

/** Why a picked file cannot go, or null. The server checks the content as well. */
export function documentProblem(file) {
  if (!ICONS[fileExtension(file.name)]) return `Цей тип файлу не підтримується: «${file.name}»`;
  if (file.size === 0) return `Файл порожній: «${file.name}»`;
  if (file.size > MAX_DOCUMENT_MB * 1024 * 1024) return `Документ «${file.name}» завеликий: до ${MAX_DOCUMENT_MB} МБ`;
  return null;
}

/** What stands for a message's files where there is no room for them (a quote). Mirrors the server. */
export function filesLabel(photos = [], documents = []) {
  const parts = [];
  if (photos.length) parts.push(photos.length === 1 ? 'Фото' : `Фото (${photos.length})`);
  if (documents.length) {
    parts.push(documents.length === 1 ? `Документ: ${documents[0].file_name}` : `Документи (${documents.length})`);
  }
  return parts.join(' · ');
}

// All files of one message together. Mirrors settings.max_message_mb.
export const MAX_MESSAGE_MB = 60;

/** Why these files cannot go in one message, or null. */
export function messageSizeProblem(files) {
  const total = files.reduce((sum, file) => sum + file.size, 0);
  if (total <= MAX_MESSAGE_MB * 1024 * 1024) return null;
  return `Разом файли завеликі: до ${MAX_MESSAGE_MB} МБ в одному повідомленні`;
}

function wrap(inner: string, size = 20): string {
  return `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${inner}</svg>`;
}

export const icons = {
  overview: wrap(
    '<rect x="3" y="3" width="7" height="7" rx="2"/><rect x="14" y="3" width="7" height="7" rx="2"/><rect x="3" y="14" width="7" height="7" rx="2"/><rect x="14" y="14" width="7" height="7" rx="2"/>',
  ),
  charts: wrap(
    '<path d="M3 17l5-6 4 3 5-8 4 5"/><path d="M3 21h18"/>',
  ),
  body: wrap(
    '<circle cx="12" cy="5" r="2.4"/><path d="M12 8v6"/><path d="M8 21l4-7 4 7"/><path d="M6 11l6-1 6 1"/>',
  ),
  import: wrap(
    '<path d="M12 16V4"/><path d="M7 9l5-5 5 5"/><path d="M5 20h14"/>',
  ),
  sun: wrap(
    '<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>',
  ),
  moon: wrap('<path d="M20 14.5A8 8 0 0 1 9.5 4a8 8 0 1 0 10.5 10.5z"/>'),
  trash: wrap(
    '<path d="M4 7h16"/><path d="M9 7V5h6v2"/><path d="M6 7l1 13h10l1-13"/><path d="M10 11v5M14 11v5"/>',
  ),
  plus: wrap('<path d="M12 5v14M5 12h14"/>'),
  arrow: wrap('<path d="M5 12h14"/><path d="M13 6l6 6-6 6"/>'),
  file: wrap(
    '<path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z"/><path d="M14 3v5h5"/><path d="M9 13h6M9 17h4"/>',
  ),
  check: wrap('<path d="M20 6L9 17l-5-5"/>'),
  more: wrap(
    '<circle cx="5" cy="12" r="1.4" fill="currentColor"/><circle cx="12" cy="12" r="1.4" fill="currentColor"/><circle cx="19" cy="12" r="1.4" fill="currentColor"/>',
  ),
  viewOnce: wrap(
    '<path d="M3 12s3.3-6.5 9-6.5S21 12 21 12s-3.3 6.5-9 6.5S3 12 3 12Z"/><circle cx="12" cy="12" r="2.6"/><path d="M4 4l16 16"/>',
  ),
  play: wrap(
    '<path d="M8 5.5v13l11-6.5z" fill="currentColor" stroke="none"/>',
  ),
  pause: wrap(
    '<rect x="7" y="5" width="3.5" height="14" rx="1" fill="currentColor" stroke="none"/><rect x="13.5" y="5" width="3.5" height="14" rx="1" fill="currentColor" stroke="none"/>',
  ),
  volume: wrap(
    '<path d="M4 9v6h4l5 4V5L8 9z"/><path d="M16 8.5a5 5 0 0 1 0 7"/><path d="M18.5 6a8 8 0 0 1 0 12"/>',
  ),
  volumeOff: wrap(
    '<path d="M4 9v6h4l5 4V5L8 9z"/><path d="M16 9l5 6M21 9l-5 6"/>',
  ),
  alert: wrap('<circle cx="12" cy="12" r="9"/><path d="M12 8v5"/><path d="M12 16h.01"/>'),
  download: wrap(
    '<path d="M12 4v12"/><path d="M7 11l5 5 5-5"/><path d="M5 20h14"/>',
  ),
  spark: wrap(
    '<path d="M12 3l1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8z"/>',
  ),
  mail: wrap(
    '<rect x="3" y="5" width="18" height="14" rx="2"/><path d="M3 7l9 6 9-6"/>',
  ),
  profile: wrap(
    '<circle cx="12" cy="8" r="3.2"/><path d="M5 20c.5-4.2 3-6.2 7-6.2s6.5 2 7 6.2"/>',
  ),
  friends: wrap(
    '<circle cx="9" cy="8" r="3"/><path d="M3.5 20c.4-4 2.6-6 5.5-6s5.1 2 5.5 6"/><circle cx="17" cy="9" r="2.4"/><path d="M16 14c2.6 0 4.2 1.8 4.5 5"/>',
  ),
  logout: wrap(
    '<path d="M10 4H6a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2h4"/><path d="M14 8l4 4-4 4"/><path d="M18 12H9"/>',
  ),
  copy: wrap(
    '<rect x="9" y="9" width="11" height="11" rx="2"/><path d="M5 15V6a2 2 0 0 1 2-2h9"/>',
  ),
  close: wrap('<path d="M6 6l12 12M18 6L6 18"/>'),
  chat: wrap(
    '<path d="M20 15a3 3 0 0 1-3 3H8l-4 3V7a3 3 0 0 1 3-3h10a3 3 0 0 1 3 3z"/>',
  ),
  emoji: wrap(
    '<circle cx="12" cy="12" r="9"/><path d="M8.5 14.5c1 1.4 2.2 2 3.5 2s2.5-.6 3.5-2"/><path d="M9 9.5h.01M15 9.5h.01"/>',
  ),
  attach: wrap(
    '<path d="M20.5 11.5l-7.8 7.8a5 5 0 0 1-7.1-7.1l8.5-8.5a3.4 3.4 0 0 1 4.8 4.8l-8.5 8.5a1.8 1.8 0 0 1-2.5-2.5l7.8-7.8"/>',
  ),
  send: wrap(
    '<path d="M21 3L10 14"/><path d="M21 3l-7 18-4-7-7-4z"/>',
  ),
  image: wrap(
    '<rect x="3" y="4" width="18" height="16" rx="3"/><circle cx="9" cy="10" r="1.6"/><path d="M4 17l5-5 4 4 3-3 4 4"/>',
  ),
  video: wrap(
    '<rect x="3" y="5" width="13" height="14" rx="3"/><path d="M16 10l5-3v10l-5-3z"/>',
  ),
  back: wrap('<path d="M19 12H5"/><path d="M11 6l-6 6 6 6"/>'),
  mic: wrap(
    '<rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5 11a7 7 0 0 0 14 0"/><path d="M12 18v3"/>',
  ),
  videoNote: wrap(
    '<circle cx="12" cy="12" r="9"/><path d="M10 8.5l6 3.5-6 3.5z"/>',
  ),
  stop: wrap('<rect x="6" y="6" width="12" height="12" rx="2"/>'),
  scale: wrap(
    '<path d="M12 3v18"/><path d="M5 7h14"/><path d="M5 7l-3 7h6z"/><path d="M19 7l-3 7h6z"/>',
  ),
} as const;

export type IconName = keyof typeof icons;

// Line icons of the sidebar (same drawings as the old app/web/layout.js).
import type { ReactElement } from "react";

const icon = (body: ReactElement) => (
  <svg viewBox="0 0 20 20" width="18" height="18" fill="none" stroke="currentColor" strokeWidth="1.5"
       strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">{body}</svg>
);

export const Icons = {
  panel: icon(<><rect x="2.5" y="3.5" width="15" height="13" rx="2.5" /><path d="M7.5 3.8v12.4" /></>),
  plus: icon(<path d="M10 4v12M4 10h12" />),
  search: icon(<><circle cx="9" cy="9" r="5.5" /><path d="m13.2 13.2 3.8 3.8" /></>),
  chat: icon(<path d="M4 4.5h12a1.5 1.5 0 0 1 1.5 1.5v7a1.5 1.5 0 0 1-1.5 1.5H9l-4 3v-3H4A1.5 1.5 0 0 1 2.5 13V6A1.5 1.5 0 0 1 4 4.5Z" />),
  projects: icon(<path d="M2.5 6.5v8A1.5 1.5 0 0 0 4 16h12a1.5 1.5 0 0 0 1.5-1.5V8A1.5 1.5 0 0 0 16 6.5H10L8.5 4.5H4A1.5 1.5 0 0 0 2.5 6v.5" />),
  connections: icon(<><path d="M8 12a3 3 0 0 0 4.2.3l2.6-2.6a3 3 0 0 0-4.2-4.2l-.9.9" /><path d="M12 8a3 3 0 0 0-4.2-.3L5.2 10.3a3 3 0 0 0 4.2 4.2l.9-.9" /></>),
  model: icon(<><rect x="5" y="5" width="10" height="10" rx="2" /><path d="M8 2.5v2.5M12 2.5v2.5M8 15v2.5M12 15v2.5M2.5 8h2.5M2.5 12h2.5M15 8h2.5M15 12h2.5" /></>),
  skills: icon(<path d="M10 2.8 11.7 8l5.3 2-5.3 2L10 17.2 8.3 12 3 10l5.3-2Z" />),
  mcp: icon(<><rect x="3" y="3.5" width="14" height="5" rx="1.5" /><rect x="3" y="11.5" width="14" height="5" rx="1.5" /><path d="M6 6h.01M6 14h.01M9.5 6h4.5M9.5 14h4.5" /></>),
  sun: icon(<><circle cx="10" cy="10" r="3.2" /><path d="M10 2.5v1.8M10 15.7v1.8M2.5 10h1.8M15.7 10h1.8M4.7 4.7l1.3 1.3M14 14l1.3 1.3M4.7 15.3 6 14M14 6l1.3-1.3" /></>),
  moon: icon(<path d="M16.5 12.2A6.5 6.5 0 0 1 7.8 3.5a6.5 6.5 0 1 0 8.7 8.7Z" />),
  auto: icon(<><rect x="2.5" y="3.5" width="15" height="10" rx="1.5" /><path d="M7 16.5h6M10 13.5v3" /></>),
  person: icon(<><circle cx="10" cy="7" r="3.2" /><path d="M3.8 17a6.2 6.2 0 0 1 12.4 0" /></>),
  chevron: icon(<path d="m6 8 4 4 4-4" />),
  down: icon(<path d="M10 4v11.5M5 10.5l5 5 5-5" />),
  check: icon(<path d="M4 10.5 8.2 14.5 16 6" />),
  minus: icon(<path d="M5 10h10" />),
  warning: icon(<><path d="M10 3.2 17.5 16H2.5Z" /><path d="M10 8.3v3.6M10 14h.01" /></>),
  upload: icon(<path d="M10 12.5v-9M6.5 7 10 3.5 13.5 7M4 14.5v1A1.5 1.5 0 0 0 5.5 17h9a1.5 1.5 0 0 0 1.5-1.5v-1" />),
  download: icon(<path d="M10 3.5v9M6.5 9 10 12.5 13.5 9M4 14.5v1A1.5 1.5 0 0 0 5.5 17h9a1.5 1.5 0 0 0 1.5-1.5v-1" />),
  trash: icon(<path d="M3.5 5.5h13M8 5.5V4h4v1.5M5.5 5.5l.8 10.2a1.5 1.5 0 0 0 1.5 1.3h4.4a1.5 1.5 0 0 0 1.5-1.3l.8-10.2M8.5 8.5v5.5M11.5 8.5v5.5" />),
  // Ctrl+K commands, the source panel and «Hôm nay» (2026-12-18).
  text: icon(<path d="M3 15.5 7 4.5l4 11M4.4 12h5.2M12.5 15.5l2.5-6.5 2.5 6.5M13.3 13.5h3.4" />),
  density: icon(<path d="M3.5 5h13M3.5 8.5h13M3.5 12h13M3.5 15.5h13" />),
  // «Mở trên web» (a globe) / «Mở trong app» (a window), layout/SurfaceSwitch.tsx.
  web: icon(<><circle cx="10" cy="10" r="7" /><path d="M3 10h14M10 3c2 2.2 2.8 4.5 2.8 7s-.8 4.8-2.8 7c-2-2.2-2.8-4.5-2.8-7S8 5.2 10 3Z" /></>),
  app: icon(<><rect x="2.5" y="3.5" width="15" height="13" rx="2" /><path d="M2.5 7.5h15M5 5.5h.01M7 5.5h.01" /></>),
  motion: icon(<path d="M2.5 7h4M1.5 10h5M2.5 13h4M9.5 15.5l7-5.5-7-5.5Z" />),
  folder: icon(<path d="M3 6a1.5 1.5 0 0 1 1.5-1.5h3.2l1.8 2h6A1.5 1.5 0 0 1 17 8v6.5a1.5 1.5 0 0 1-1.5 1.5h-11A1.5 1.5 0 0 1 3 14.5Z" />),
  file: icon(<><path d="M5.5 2.5h6l3.5 3.5v11.5h-9.5Z" /><path d="M11.5 2.5V6H15M8 10h4.5M8 13h4.5" /></>),
  timetable: icon(<><rect x="3" y="3.5" width="14" height="13" rx="2" /><path d="M3 8h14M7.8 8v8.5M12.4 8v8.5" /></>),
  pin: icon(<path d="M7.5 3.5h5l-.8 4.3 2.8 2.7v1.5h-9v-1.5l2.8-2.7ZM10 12v4.5" />),
  unpin: icon(<><rect x="2.5" y="3.5" width="15" height="13" rx="2.5" /><path d="M12.5 3.8v12.4" /></>),
  settings: icon(<><path d="M3 6h7M14 6h3M3 14h3M10 14h7" /><circle cx="12" cy="6" r="2" /><circle cx="8" cy="14" r="2" /></>),
  pencil: icon(<path d="m4 16 .8-3.4 8.6-8.6a1.6 1.6 0 0 1 2.3 0l.3.3a1.6 1.6 0 0 1 0 2.3L7.4 15.2ZM12 5.5l2.5 2.5" />),
  calendar: icon(<><rect x="3" y="4.5" width="14" height="12" rx="2" /><path d="M3 8.5h14M7 2.8v3.4M13 2.8v3.4" /></>),
  refresh: icon(<path d="M15.5 8A5.8 5.8 0 0 0 4.7 6.3M4.5 12a5.8 5.8 0 0 0 10.8 1.7M4.5 3.5v3h3M15.5 16.5v-3h-3" />),
};

/**
 * nav.js — shared navbar for all pages.
 * Add a new page here and it appears everywhere automatically.
 *
 * To use on any page:
 *   1. Add <div id="nav-root"></div> at the top of <body>
 *   2. Add <script src="/static/nav.js"></script> in <head>
 */

const NAV_PAGES = [
  { label: 'Portfolio', href: '/'         },
  { label: 'Screener',  href: '/screener' },
  // Add new pages here — they appear in the navbar on every page
];

document.addEventListener('DOMContentLoaded', function injectNav() {
  const currentPath = window.location.pathname;

  const tabs = NAV_PAGES.map(page => {
    const isActive = page.href === '/'
      ? currentPath === '/'
      : currentPath.startsWith(page.href);

    return `<a
      href="${page.href}"
      style="
        font-size:12px; font-weight:500; text-decoration:none;
        padding:6px 12px; border-radius:6px;
        font-family:'Geist',system-ui,sans-serif;
        transition: color .15s, background .15s;
        color: ${isActive ? '#fff' : 'var(--sub)'};
        background: ${isActive ? 'rgba(255,255,255,.08)' : 'transparent'};
      "
      onmouseover="if(!${isActive}){this.style.color='var(--text)';this.style.background='rgba(255,255,255,.05)'}"
      onmouseout="if(!${isActive}){this.style.color='var(--sub)';this.style.background='transparent'}"
    >${page.label}</a>`;
  }).join('');

  const html = `
    <nav style="
      background: #131316;
      border-bottom: 1px solid #27272b;
      display: flex; align-items: center;
      padding: 0 24px; gap: 16px; height: 52px;
      position: sticky; top: 0; z-index: 20;
    ">
      <a href="/" style="
        font-family:'Geist',system-ui,sans-serif;
        font-size:14px; font-weight:600; color:#fff;
        text-decoration:none; display:flex; align-items:center; gap:8px;
      ">
        <div style="width:7px;height:7px;border-radius:50%;background:#22c55e;"></div>
        IDX Analytics
      </a>
      <div style="width:1px;height:18px;background:#27272b;"></div>
      <div style="display:flex;align-items:center;gap:2px;">
        ${tabs}
      </div>
      <div style="margin-left:auto;display:flex;align-items:center;gap:8px;font-size:11px;color:#71717a;">
        <div id="nav-status-dot" style="width:6px;height:6px;border-radius:50%;background:#3f3f46;transition:background .3s;"></div>
        <span id="nav-status-text">Ready</span>
      </div>
    </nav>
  `;

  // Inject into #nav-root if it exists, otherwise prepend to body
  const root = document.getElementById('nav-root');
  if (root) {
    root.innerHTML = html;
  } else {
    document.body.insertAdjacentHTML('afterbegin', html);
  }
});

// Helper — other scripts can call these to update the status dot
function navSetStatus(text, live = false) {
  const dot  = document.getElementById('nav-status-dot');
  const span = document.getElementById('nav-status-text');
  if (dot)  dot.style.background  = live ? '#22c55e' : '#3f3f46';
  if (dot)  dot.style.boxShadow   = live ? '0 0 6px #22c55e' : 'none';
  if (span) span.textContent      = text;
}

import { useEffect, useRef, useState } from 'react';
import { zh } from './locales/zh-CN.js';
import { pageFromHash, pageIds } from './model.js';
import { readTheme, resolveTheme, saveTheme, type ThemePreference } from './preferences.js';
import { Icon } from './components/Icon.js';
import { ThemePicker } from './components/ThemePicker.js';
import { Overview } from './pages/Overview.js';
import { Health } from './pages/Health.js';
import { Portfolio } from './pages/Portfolio.js';
import { Strategies } from './pages/Strategies.js';

import { Trading } from './pages/Trading.js';
import { DataProvider } from './data.js';

const pages = { overview: Overview, health: Health, portfolio: Portfolio, strategies: Strategies, trading: Trading };

function initialTheme(): ThemePreference {
  try { return readTheme(window.localStorage); } catch { return 'system'; }
}

export function App() {
  const [revision, setRevision] = useState(0);
  const [page, setPage] = useState(() => pageFromHash(window.location.hash));
  const [menuOpen, setMenuOpen] = useState(false);
  const [theme, setTheme] = useState<ThemePreference>(initialTheme);
  const headingRef = useRef<HTMLHeadingElement>(null);
  const menuRef = useRef<HTMLButtonElement>(null);
  const focusPending = useRef(false);

  useEffect(() => {
    const navigate = () => { focusPending.current = true; setPage(pageFromHash(window.location.hash)); setMenuOpen(false); };
    window.addEventListener('hashchange', navigate);
    return () => window.removeEventListener('hashchange', navigate);
  }, []);

  useEffect(() => {
    document.title = `${zh.routes[page].title} · ${zh.brand}`;
    if (focusPending.current) { headingRef.current?.focus(); focusPending.current = false; }
  }, [page]);

  useEffect(() => {
    const media = window.matchMedia('(prefers-color-scheme: dark)');
    const apply = () => { document.documentElement.dataset.theme = resolveTheme(theme, media.matches); };
    apply();
    try { saveTheme(window.localStorage, theme); } catch { /* Browser storage is optional. */ }
    media.addEventListener('change', apply);
    return () => media.removeEventListener('change', apply);
  }, [theme]);

  const Page = pages[page];
  return <div className="app-shell">
    <a className="skip-link" href="#main-content" onClick={(event) => { event.preventDefault(); document.getElementById('main-content')?.focus(); }}>{zh.skip}</a>
    <aside className="sidebar" onKeyDown={(event) => { if (event.key === 'Escape' && menuOpen) { setMenuOpen(false); menuRef.current?.focus(); } }}>
      <div className="brand-row"><a className="brand" href="#/overview" aria-label={`${zh.brand} · ${zh.routes.overview.title}`}><span className="brand-mark" aria-hidden="true"><Icon name="layers" /></span><span><strong>{zh.brand}</strong><small>{zh.workspace}</small></span></a><button ref={menuRef} className="menu-toggle" aria-label={menuOpen ? zh.closeMenu : zh.menu} aria-expanded={menuOpen} aria-controls="sidebar-content" onClick={() => setMenuOpen(!menuOpen)}><Icon name={menuOpen ? 'close' : 'menu'} /></button></div>
      <div id="sidebar-content" className={`sidebar-content ${menuOpen ? 'is-open' : ''}`}>
        <div className="nav-label">{zh.workspace}</div>
        <nav aria-label={zh.navigation}>{pageIds.map((id) => <a key={id} href={`#/${id}`} aria-current={page === id ? 'page' : undefined} onClick={() => { if (page === id) { setMenuOpen(false); headingRef.current?.focus(); } }}><Icon name={id} /><span>{zh.routes[id].title}</span>{page === id && <span className="nav-indicator" aria-hidden="true" />}</a>)}</nav>
        <div className="sidebar-bottom"><div className="local-note"><Icon name="shield" /><div><strong>{zh.local}</strong><p>{zh.boundary}</p></div></div><ThemePicker value={theme} onChange={setTheme} /><p className="phase-note">{zh.phase}</p></div>
      </div>
    </aside>
    <div className="workspace"><header className="topbar"><span>{zh.workspace}<span className="breadcrumb-separator" aria-hidden="true">/</span><strong>{zh.routes[page].title}</strong></span><span className="offline-label"><span className="status-dot" />{zh.offline}</span></header>
      <main id="main-content" tabIndex={-1}><div className="page-heading"><div><p className="eyebrow">{zh.routes[page].label}</p><h1 ref={headingRef} tabIndex={-1}>{zh.routes[page].title}</h1><p className="page-description">{zh.routes[page].description}</p></div><span className="stage-label">{zh.local}</span></div><div className="notice"><Icon name="shield" /><p>{zh.notice}</p></div><button className="refresh-button" onClick={() => setRevision((r) => r + 1)}>重读本地快照</button><DataProvider revision={revision}><div className="page-content"><Page /></div></DataProvider><footer>{zh.footer}</footer></main>
    </div>
  </div>;
}

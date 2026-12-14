import { Activity, ArrowLeft, Bell, ChevronRight, Command, FileVideo, LayoutDashboard, LogOut, MapPinned, Moon, Search, Settings2, ShieldCheck, Sun, Users } from 'lucide-react';
import { NavLink, Outlet, Link } from 'react-router-dom';
import { Brand } from './Brand';

export function GovShell({ theme, toggleTheme }: { theme: 'light' | 'dark'; toggleTheme: () => void }) {
  return (
    <div className="gov-shell">
      <aside className="gov-sidebar">
        <div className="gov-brand-row"><Brand compact /><span className="gov-mode-tag">OPS</span></div>
        <div className="gov-workspace"><span className="workspace-icon">LG</span><span><b>Local Government Unit</b><small>Operations workspace</small></span><ChevronRight size={15} /></div>
        <span className="sidebar-label">WORKSPACE</span>
        <nav className="gov-nav" aria-label="Government workspace navigation">
          <NavLink to="/government" end><LayoutDashboard size={17} />Overview</NavLink>
          <NavLink to="/government/detection"><FileVideo size={17} />Detection workspace</NavLink>
          <NavLink to="/map"><MapPinned size={17} />Public map <ArrowLeft className="external-arrow" size={13} /></NavLink>
        </nav>
        <span className="sidebar-label">MANAGEMENT</span>
        <div className="gov-nav gov-nav--disabled"><span><Users size={17} />Personnel & roles</span><span><ShieldCheck size={17} />Verification queue</span><span><Settings2 size={17} />System settings</span></div>
        <div className="sidebar-bottom"><div className="operator-card"><div className="operator-avatar">OP</div><div><b>Preview operator</b><small>Unauthenticated demo</small></div><LogOut size={15} /></div><Link to="/" className="back-public"><ArrowLeft size={14} /> Return to public site</Link></div>
      </aside>
      <div className="gov-main">
        <header className="gov-topbar"><div className="gov-breadcrumb"><Command size={15} /><span>ROADS OPERATIONS</span><ChevronRight size={13} /><b>Workspace preview</b></div><div className="gov-top-actions"><span className="preview-chip">DEMO / NOT AUTHENTICATED</span><button className="icon-button" title="Search (preview only)" aria-label="Search"><Search size={17} /></button><button className="icon-button" title="Notifications (preview only)" aria-label="Notifications"><Bell size={17} /></button><button className="theme-toggle" onClick={toggleTheme} aria-label="Toggle theme">{theme === 'light' ? <Moon size={16} /> : <Sun size={16} />}</button></div></header>
        <main className="gov-content"><Outlet /></main>
        <footer className="gov-footer"><span><Activity size={13} /> ROADS operations interface preview</span><span>Authentication and permissions are not configured</span></footer>
      </div>
    </div>
  );
}

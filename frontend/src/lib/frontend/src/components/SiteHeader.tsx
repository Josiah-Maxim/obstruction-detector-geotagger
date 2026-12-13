import { ArrowUpRight, Menu, Moon, Sun, Volume2, X, Type } from 'lucide-react';
import { useState } from 'react';
import { Link, NavLink } from 'react-router-dom';
import { Brand } from './Brand';

type Props = {
  theme: 'light' | 'dark';
  toggleTheme: () => void;
  onRead: () => void;
  increaseText: () => void;
  decreaseText: () => void;
};

export function SiteHeader({ theme, toggleTheme, onRead, increaseText, decreaseText }: Props) {
  const [open, setOpen] = useState(false);
  const close = () => setOpen(false);
  return (
    <header className="site-header">
      <div className="header-inner">
        <Brand />
        <button className="mobile-menu" onClick={() => setOpen(v => !v)} aria-label={open ? 'Close navigation' : 'Open navigation'}>
          {open ? <X size={21} /> : <Menu size={21} />}
        </button>
        <nav className={`main-nav ${open ? 'main-nav--open' : ''}`} aria-label="Main navigation">
          <NavLink to="/" end onClick={close}>Overview</NavLink>
          <NavLink to="/map" onClick={close}>Public map</NavLink>
          <a href="/#how-it-works" onClick={close}>How it works</a>
          <a href="/#about" onClick={close}>About</a>
        </nav>
        <div className="header-actions">
          <div className="access-tools" aria-label="Accessibility controls">
            <button className="icon-button" onClick={decreaseText} aria-label="Decrease text size" title="Decrease text size"><Type size={14} /><span>−</span></button>
            <button className="icon-button" onClick={increaseText} aria-label="Increase text size" title="Increase text size"><Type size={14} /><span>+</span></button>
            <button className="icon-button" onClick={onRead} aria-label="Read page aloud" title="Read page aloud"><Volume2 size={16} /></button>
          </div>
          <button className="theme-toggle" onClick={toggleTheme} aria-label={`Switch to ${theme === 'light' ? 'dark' : 'light'} mode`} title="Toggle theme">
            {theme === 'light' ? <Moon size={16} /> : <Sun size={16} />}
          </button>
          <Link to="/government/sign-in" className="button button--dark button--small">Government access <ArrowUpRight size={15} /></Link>
        </div>
      </div>
    </header>
  );
}

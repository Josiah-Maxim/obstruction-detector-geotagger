import { ArrowUpRight } from 'lucide-react';
import { Link } from 'react-router-dom';
import { Brand } from './Brand';

export function SiteFooter() {
  return (
    <footer className="site-footer">
      <div className="footer-top">
        <div><Brand /><p>From road footage to<br />smarter road management.</p></div>
        <div className="footer-links"><span className="eyebrow">EXPLORE</span><Link to="/map">Public map</Link><Link to="/services">Services</Link><Link to="/faq">FAQ</Link></div>
        <div className="footer-links"><span className="eyebrow">PLATFORM</span><Link to="/government/sign-in">Government access <ArrowUpRight size={13} /></Link><a href="/#about">About ROADS</a><a href="/#contact">Contact</a></div>
        <div className="footer-note"><span className="eyebrow">BUILT FOR BETTER ROADS</span><p>AI-assisted observation.<br />Location-aware insight.<br />Human-led decisions.</p></div>
      </div>
      <div className="footer-bottom"><span>© {new Date().getFullYear()} ROADS — Roadside Obstruction Analysis System</span><span>Public information · Government operations</span></div>
    </footer>
  );
}

import { ArrowLeft, ArrowUpRight, LockKeyhole, ShieldCheck } from 'lucide-react';
import { FormEvent, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { Brand } from '../components/Brand';

export function GovernmentSignIn() {
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [notice, setNotice] = useState('');
  const navigate = useNavigate();
  function submit(e: FormEvent) {
    e.preventDefault();
    setNotice('Government authentication is not connected yet. No credentials were sent or stored. You can open the clearly labelled interface preview to inspect the workspace.');
  }
  return <main id="main-content" className="signin-page"><div className="signin-left"><div className="signin-brand"><Brand /></div><div className="signin-main"><span className="eyebrow"><span className="eyebrow-rule" /> RESTRICTED WORKSPACE / 02</span><h1>For the people<br />who keep roads<br /><em>moving.</em></h1><p>Government operations workspace for submitting road footage, running detection, and reviewing location-aware findings.</p><div className="signin-points"><span><ShieldCheck size={16} /> Role-based access planned</span><span><LockKeyhole size={16} /> Restricted operations</span></div></div><div className="signin-bottom">ROADS / GOVERNMENT OPERATIONS <span>ACCESS PORTAL</span></div></div><div className="signin-right"><Link to="/" className="back-link"><ArrowLeft size={15} /> Back to public site</Link><div className="signin-card"><div className="signin-card-mark"><LockKeyhole size={22} /></div><span className="eyebrow">AUTHORIZED PERSONNEL</span><h2>Sign in to ROADS</h2><p>Use your organization's authorized account to access operational tools.</p><form onSubmit={submit}><label>Government email<input type="email" value={email} onChange={e => setEmail(e.target.value)} placeholder="name@agency.gov" required autoComplete="username" /></label><label>Password<input type="password" value={password} onChange={e => setPassword(e.target.value)} placeholder="Enter your password" required autoComplete="current-password" /></label><button className="button button--dark button--full" type="submit">Continue securely <ArrowUpRight size={16} /></button></form>{notice && <div className="form-notice" role="status">{notice}</div>}<div className="signin-divider"><span /> <small>PREVIEW ACCESS</small> <span /></div><button className="button button--outline button--full" onClick={() => navigate('/government')}>Open workspace preview <ArrowUpRight size={15} /></button><small className="signin-footnote">Preview only. Authentication, account creation, and permission enforcement are not implemented in the current API.</small></div></div></main>;
}

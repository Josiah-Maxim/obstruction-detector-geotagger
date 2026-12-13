import { ArrowLeft, ArrowUpRight, Eye, EyeOff, LoaderCircle, LockKeyhole, ShieldCheck } from 'lucide-react';
import { FormEvent, useRef, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { Brand } from '../components/Brand';

const DEMO_CREDENTIALS = {
  email: 'zzzz@ladybug.com',
  password: 'badap_si_kiel',
};

export function GovernmentSignIn({ onAuthenticated }: { onAuthenticated: () => boolean }) {
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [notice, setNotice] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const submitLock = useRef(false);
  const navigate = useNavigate();

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (submitLock.current) return;
    submitLock.current = true;
    setIsSubmitting(true);
    setNotice('');

    try {
      if (
        email.trim().toLowerCase() !== DEMO_CREDENTIALS.email
        || password !== DEMO_CREDENTIALS.password
      ) {
        setNotice('The government email or password is incorrect. Please try again.');
        setPassword('');
        return;
      }
      if (!onAuthenticated()) {
        setNotice('This browser could not save the demo sign-in for this session. Enable session storage and try again.');
        return;
      }
      navigate('/government/detection', { replace: true });
    } finally {
      submitLock.current = false;
      setIsSubmitting(false);
    }
  }

  return <main id="main-content" className="signin-page">
    <div className="signin-left">
      <div className="signin-brand"><Brand /></div>
      <div className="signin-main">
        <span className="eyebrow"><span className="eyebrow-rule" /> RESTRICTED WORKSPACE / 02</span>
        <h1>For the people<br />who keep roads<br /><em>moving.</em></h1>
        <p>Government operations workspace for submitting road footage, running detection, and reviewing location-aware findings.</p>
        <div className="signin-points">
          <span><ShieldCheck size={16} /> Role-based access planned</span>
          <span><LockKeyhole size={16} /> Restricted operations</span>
        </div>
      </div>
      <div className="signin-bottom">ROADS / GOVERNMENT OPERATIONS <span>ACCESS PORTAL</span></div>
    </div>
    <div className="signin-right">
      <Link to="/" className="back-link"><ArrowLeft size={15} /> Back to public site</Link>
      <div className="signin-card">
        <div className="signin-card-mark"><LockKeyhole size={22} /></div>
        <span className="eyebrow">AUTHORIZED PERSONNEL</span>
        <h2>Sign in to ROADS</h2>
        <p>Use the gallery-walk demo account to access the operational workspace.</p>
        <form onSubmit={submit} aria-busy={isSubmitting}>
          <label htmlFor="government-email">
            Government email
            <input
              id="government-email"
              type="email"
              value={email}
              onChange={event => setEmail(event.target.value)}
              placeholder="name@agency.gov"
              required
              autoComplete="username"
            />
          </label>
          <label htmlFor="government-password">Password</label>
          <div className="password-input-wrap">
            <input
              id="government-password"
              type={showPassword ? 'text' : 'password'}
              value={password}
              onChange={event => setPassword(event.target.value)}
              placeholder="Enter your password"
              required
              autoComplete="current-password"
            />
            <button
              className="password-visibility-toggle"
              type="button"
              aria-label={showPassword ? 'Hide password' : 'Show password'}
              aria-pressed={showPassword}
              onClick={() => setShowPassword(current => !current)}
            >
              {showPassword ? <EyeOff size={17} /> : <Eye size={17} />}
            </button>
          </div>
          <button className="button button--dark button--full" type="submit" disabled={isSubmitting}>
            {isSubmitting
              ? <><LoaderCircle className="spin" size={16} /> Signing in…</>
              : <>Continue securely <ArrowUpRight size={16} /></>}
          </button>
        </form>
        {notice && <div className="form-notice form-notice--error" role="alert">{notice}</div>}
        <div className="signin-divider"><span /> <small>PREVIEW ACCESS</small> <span /></div>
        <button className="button button--outline button--full" type="button" onClick={() => navigate('/government')}>
          Open workspace preview <ArrowUpRight size={15} />
        </button>
        <small className="signin-footnote">Gallery-walk demo only. This browser-side sign-in does not secure the API and is not suitable for production government access.</small>
      </div>
    </div>
  </main>;
}

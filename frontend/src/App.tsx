import { useEffect, useState } from 'react';
import { Navigate, Outlet, Route, Routes } from 'react-router-dom';
import { SiteHeader } from './components/SiteHeader';
import { SiteFooter } from './components/SiteFooter';
import { GovShell } from './components/GovShell';
import { Home } from './pages/Home';
import { PublicMap } from './pages/PublicMap';
import { About, FAQ, Services } from './pages/InfoPages';
import { Contact } from './pages/Contact';
import { GovernmentSignIn } from './pages/GovernmentSignIn';
import { GovernmentDashboard } from './pages/GovernmentDashboard';
import { DetectionWorkspace } from './pages/DetectionWorkspace';

const DEMO_AUTH_STORAGE_KEY = 'roads-demo-authenticated';

function hasDemoAuthentication() {
  try {
    return window.sessionStorage.getItem(DEMO_AUTH_STORAGE_KEY) === 'true';
  } catch {
    return false;
  }
}

function ProtectedDetectionRoute({ authenticated }: { authenticated: boolean }) {
  return authenticated
    ? <DetectionWorkspace />
    : <Navigate to="/government/sign-in" replace />;
}

function PublicLayout({ theme, toggleTheme, onRead, increaseText, decreaseText }: {
  theme: 'light' | 'dark'; toggleTheme: () => void; onRead: () => void; increaseText: () => void; decreaseText: () => void;
}) {
  return <><a className="skip-link" href="#main-content">Skip to main content</a><SiteHeader theme={theme} toggleTheme={toggleTheme} onRead={onRead} increaseText={increaseText} decreaseText={decreaseText} /><Outlet /><SiteFooter /></>;
}

export default function App() {
  const [theme, setTheme] = useState<'light' | 'dark'>(() => (localStorage.getItem('roads-theme') as 'light' | 'dark') || 'light');
  const [scale, setScale] = useState(1);
  const [governmentAuthenticated, setGovernmentAuthenticated] = useState(hasDemoAuthentication);
  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    localStorage.setItem('roads-theme', theme);
  }, [theme]);
  useEffect(() => { document.documentElement.style.fontSize = `${16 * scale}px`; }, [scale]);
  function readPage() {
    const speech = (window as unknown as {
        speechSynthesis?: SpeechSynthesis
    }).speechSynthesis;

    if (!speech) {
        window.alert('Read-aloud is not supported by this browser.');
        return;
    }

    speech.cancel();

    const text = document.querySelector('main')
        ?.textContent?.replace(/\s+/g, ' ').trim();

    if (text) {
        speech.speak(new SpeechSynthesisUtterance(text));
    }
}
  const toggleTheme = () => setTheme(current => current === 'light' ? 'dark' : 'light');
  const increaseText = () => setScale(current => Math.min(1.25, Number((current + 0.05).toFixed(2))));
  const decreaseText = () => setScale(current => Math.max(0.9, Number((current - 0.05).toFixed(2))));
  function authenticateDemoUser() {
    try {
      window.sessionStorage.setItem(DEMO_AUTH_STORAGE_KEY, 'true');
    } catch {
      return false;
    }
    setGovernmentAuthenticated(true);
    return true;
  }
  function logoutDemoUser() {
    try {
      window.sessionStorage.removeItem(DEMO_AUTH_STORAGE_KEY);
    } catch (error) {
      console.error('Could not clear the demo sign-in state from this browser session.', error);
    }
    setGovernmentAuthenticated(false);
  }

  return <div className="app-root">
    <Routes>
      <Route element={<PublicLayout theme={theme} toggleTheme={toggleTheme} onRead={readPage} increaseText={increaseText} decreaseText={decreaseText} />}>
        <Route path="/" element={<Home />} />
        <Route path="/map" element={<PublicMap />} />
        <Route path="/about" element={<About />} />
        <Route path="/services" element={<Services />} />
        <Route path="/faq" element={<FAQ />} />
        <Route path="/contact" element={<Contact />} />
      </Route>
      <Route path="/government/sign-in" element={<GovernmentSignIn onAuthenticated={authenticateDemoUser} />} />
      <Route path="/government" element={<GovShell
        theme={theme}
        toggleTheme={toggleTheme}
        authenticated={governmentAuthenticated}
        onLogout={logoutDemoUser}
      />}>
        <Route index element={<GovernmentDashboard />} />
        <Route path="detection" element={<ProtectedDetectionRoute authenticated={governmentAuthenticated} />} />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  </div>;
}

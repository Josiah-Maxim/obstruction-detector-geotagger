import { Link } from 'react-router-dom';

export function Brand({ compact = false, light = false }: { compact?: boolean; light?: boolean }) {
  return (
    <Link to="/" className={`brand ${compact ? 'brand--compact' : ''} ${light ? 'brand--light' : ''}`} aria-label="ROADS home">
      <span className="brand-mark" aria-hidden="true"><span /><span /><span /></span>
      <span className="brand-word">ROADS<span className="brand-period">.</span>{!compact && <small>ROADSIDE OBSTRUCTION ANALYSIS SYSTEM</small>}</span>
    </Link>
  );
}

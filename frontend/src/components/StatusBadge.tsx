import type { ReactNode } from 'react';

export function StatusBadge({ children, tone = 'neutral' }: { children: ReactNode; tone?: 'neutral' | 'good' | 'warning' | 'accent' }) {
  return <span className={`status-badge status-badge--${tone}`}><i />{children}</span>;
}

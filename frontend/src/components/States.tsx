import { AlertTriangle, Inbox, Loader2 } from "lucide-react";
import type { ReactNode } from "react";

export const LoadingState = ({ label = "Loading…" }: { label?: string }) => (
  <div className="state" role="status">
    <Loader2 size={18} className="spin" aria-hidden="true" /> <span>{label}</span>
  </div>
);

export const EmptyState = ({ title, children }: { title: string; children?: ReactNode }) => (
  <div className="state">
    <Inbox size={20} aria-hidden="true" />
    <strong>{title}</strong>
    {children && <p>{children}</p>}
  </div>
);

export const ErrorState = ({ title, children, onRetry }: { title: string; children?: ReactNode; onRetry?: () => void }) => (
  <div className="state state-error" role="alert">
    <AlertTriangle size={20} aria-hidden="true" />
    <strong>{title}</strong>
    {children && <p>{children}</p>}
    {onRetry && (
      <button type="button" className="btn" onClick={onRetry}>
        Retry
      </button>
    )}
  </div>
);

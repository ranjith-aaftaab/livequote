import { Button } from "./ui/button";

export function ErrorState({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <div role="alert" className="rounded-card border border-border bg-surface p-6">
      <p className="text-body">{message}</p>
      <p className="mt-1 text-caption text-muted">
        Is the backend running? Start it with make dev.
      </p>
      {onRetry && (
        <Button className="mt-3" onClick={onRetry}>
          Try again
        </Button>
      )}
    </div>
  );
}

export function Empty({ text, action }: { text: string; action?: React.ReactNode }) {
  return (
    <div className="rounded-card border border-dashed border-border p-6 text-body text-muted">
      <p>{text}</p>
      {action && <div className="mt-3">{action}</div>}
    </div>
  );
}

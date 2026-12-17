import { AlertTriangle, Inbox, Loader2 } from "lucide-react";
import { cn } from "@/lib/utils";

export function Loading({ label = "Loading", className }: { label?: string; className?: string }) {
  return (
    <div className={cn("flex items-center justify-center gap-2 p-6 text-muted", className)} role="status">
      <Loader2 className="size-3.5 animate-spin" /> {label}…
    </div>
  );
}

export function ErrorState({ message, onRetry, className }: { message: string; onRetry?: () => void; className?: string }) {
  return (
    <div className={cn("flex items-start gap-2 border-l-2 border-risk bg-risk/5 p-3 text-risk", className)} role="alert">
      <AlertTriangle className="mt-0.5 size-3.5 shrink-0" />
      <div className="flex-1">
        <div>{message}</div>
        {onRetry && <button onClick={onRetry} className="mt-1 text-[11px] text-accent underline-offset-2 hover:underline">Retry</button>}
      </div>
    </div>
  );
}

export function Empty({ title, detail, icon, className }: {
  title: string; detail?: React.ReactNode; icon?: React.ReactNode; className?: string;
}) {
  return (
    <div className={cn("flex flex-col items-center justify-center gap-1.5 p-6 text-center", className)}>
      <span className="text-faint [&_svg]:size-5">{icon ?? <Inbox />}</span>
      <div className="font-medium text-text">{title}</div>
      {detail && <div className="max-w-sm text-[11.5px] text-muted">{detail}</div>}
    </div>
  );
}

import { cn } from "./styles";

type Props = { label: string; value?: number; max?: number; className?: string };

export function ProgressBar({ label, value, max, className }: Props) {
  const known = value !== undefined && !!max;
  return (
    <div
      role="progressbar"
      aria-label={label}
      aria-valuenow={known ? Math.round((100 * value) / max) : undefined}
      className={cn("relative h-2 w-full overflow-hidden rounded-full bg-light-200", className)}
    >
      <div
        className={cn(
          "h-full rounded-full bg-primary",
          known ? "min-w-2 transition-[width] duration-700 ease-in-out" : "absolute w-2/5 animate-sweep"
        )}
        style={known ? { width: `${(100 * value) / max}%` } : undefined}
      />
    </div>
  );
}

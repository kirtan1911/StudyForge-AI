export function CardSkeleton({ count = 3 }: { count?: number }) {
  return (
    <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
      {Array.from({ length: count }).map((_, idx) => (
        <div key={idx} className="sf-card animate-pulse p-5">
          <div className="h-4 w-24 rounded bg-[var(--surface-muted)]" />
          <div className="mt-3 h-6 w-3/4 rounded bg-[var(--surface-muted)]" />
          <div className="mt-2 h-4 w-full rounded bg-[var(--surface-muted)]" />
          <div className="mt-4 h-2 w-full rounded-full bg-[var(--surface-muted)]" />
        </div>
      ))}
    </div>
  );
}

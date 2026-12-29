export function CardSkeleton({ count = 4 }) {
  return (
    <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
      {Array.from({ length: count }).map((_, idx) => (
        <div key={idx} className="erp-card p-5 animate-pulse space-y-3">
          <div className="h-3.5 w-24 rounded bg-slate-200 dark:bg-slate-800" />
          <div className="h-7 w-32 rounded bg-slate-200 dark:bg-slate-800" />
          <div className="h-3 w-20 rounded bg-slate-100 dark:bg-slate-800/60" />
        </div>
      ))}
    </div>
  );
}

export function TableSkeleton({ rows = 6 }) {
  return (
    <div className="erp-card p-6 animate-pulse space-y-3">
      <div className="h-5 w-44 rounded bg-slate-200 dark:bg-slate-800" />
      <div className="space-y-2.5 pt-2">
        {Array.from({ length: rows }).map((_, idx) => (
          <div key={idx} className="h-10 w-full rounded-lg bg-slate-100 dark:bg-slate-800/70" />
        ))}
      </div>
    </div>
  );
}

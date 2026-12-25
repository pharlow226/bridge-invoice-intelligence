interface MetricCardProps {
  title: string;
  value: string | number;
  description?: string;
  info?: string;
}

export function MetricCard({ title, value, description, info }: MetricCardProps) {
  return (
    <div className="bg-white dark:bg-zinc-900 border border-zinc-200 dark:border-zinc-800 rounded-lg p-4 shadow-none">
      <div className="flex items-center justify-between">
        <span className="text-xs font-medium text-zinc-500 dark:text-zinc-400">
          {title}
        </span>
        {info && (
          <span className="text-xs text-zinc-400 dark:text-zinc-500 cursor-help" title={info}>
            info
          </span>
        )}
      </div>
      <div className="text-2xl font-semibold text-zinc-900 dark:text-zinc-50 tabular-nums mt-2">
        {value}
      </div>
      {description && (
        <p className="text-xs text-zinc-500 dark:text-zinc-400 mt-2">
          {description}
        </p>
      )}
    </div>
  );
}

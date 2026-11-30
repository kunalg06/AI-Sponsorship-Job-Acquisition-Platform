import { ArrowDown, ArrowUp, ArrowUpDown } from "lucide-react";

export type SortDir = "asc" | "desc";

/** A column header that sorts. aria-sort lives on the <th>; the button inside does the work. */
export function SortHeader({ label, active, dir, onSort, className }: { label: string; active: boolean; dir: SortDir; onSort: () => void; className?: string }) {
  const Icon = !active ? ArrowUpDown : dir === "asc" ? ArrowUp : ArrowDown;
  return (
    <th scope="col" aria-sort={active ? (dir === "asc" ? "ascending" : "descending") : "none"} className={className}>
      <button type="button" onClick={onSort} className="inline-flex min-h-9 items-center pointer-coarse:min-h-11 gap-1 rounded px-1 text-[13px] font-medium text-muted-foreground hover:text-foreground">
        {label} <Icon size={12} aria-hidden className={active ? "text-foreground" : "opacity-60"} />
      </button>
    </th>
  );
}

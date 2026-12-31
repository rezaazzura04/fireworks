export interface HBarItem { key: string; label: string; value: number; display: string; sub?: string }

/** Horizontal bars with numeric labels (HTML, theme via CSS variables). */
export function HBarList({ items, ariaLabel }: { items: HBarItem[]; ariaLabel: string }) {
  const max = Math.max(...items.map((i) => i.value), 0) || 1;
  return (
    <ol className="hbars" aria-label={ariaLabel}>
      {items.map((i) => (
        <li key={i.key}>
          <span className="hb-label" title={i.sub}>{i.label}</span>
          <span className="hb-track"><span className="hb-fill" style={{ width: `${Math.max(2, (i.value / max) * 100)}%` }} /></span>
          <span className="hb-val num">{i.display}</span>
        </li>
      ))}
    </ol>
  );
}

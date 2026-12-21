/** Brand mark: a faceted gem outline on a dark tile. Static, crisp at small sizes. */
export default function Logo({ size = 32 }: { size?: number; animated?: boolean }) {
  return (
    <div
      className="grid shrink-0 place-items-center border border-white/10 bg-ink-800"
      style={{ width: size, height: size, borderRadius: Math.round(size * 0.28) }}
    >
      <svg viewBox="0 0 24 24" aria-hidden style={{ width: size * 0.56, height: size * 0.56 }}>
        <path d="M6.5 4h11l3 4.5L12 20 3.5 8.5 6.5 4Z" fill="none" stroke="var(--color-gold-300)" strokeWidth="1.6" strokeLinejoin="round" />
        <path d="M3.5 8.5h17M9.5 4 12 20l2.5-16" fill="none" stroke="var(--color-gold-300)" strokeWidth="1.1" strokeLinejoin="round" opacity="0.55" />
      </svg>
    </div>
  );
}

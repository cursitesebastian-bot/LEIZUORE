// The ZOURE mark (white strokes; the tile behind it is the page itself).
export default function BrandMark({ size = 24, className }) {
  return (
    <svg width={size} height={size} viewBox="0 0 48 48" fill="none" aria-hidden="true" focusable="false" className={className}>
      <path d="M11.5 33.5c4.6-1.8 8.2-5.4 10.6-10.5 1.8-3.8 4.4-5.5 7.6-5.5" stroke="#ffffff" strokeLinecap="round" strokeWidth="3.4" />
      <path d="M25.5 34v-6.5M31 34v-11M36.5 34v-4.5" stroke="#ffffff" strokeLinecap="round" strokeWidth="3.2" />
      <circle cx="35.5" cy="13.5" r="4.2" fill="#ffffff" />
    </svg>
  );
}

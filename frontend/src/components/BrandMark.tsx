import { FLAME_PATH } from "../brand";

/** FireWorks icon mark: a detection reticle with a heat point. Ring follows the text colour of its container (so it works in both themes); the heat point uses the accent colour. */
export function BrandMark({ size = 28, title }: { size?: number; title?: string }) {
  return (
    <svg className="brand-mark" width={size} height={size} viewBox="0 0 64 64" role={title ? "img" : undefined} aria-label={title} aria-hidden={title ? undefined : "true"} focusable="false">
      <circle cx="32" cy="32" r="22" fill="none" stroke="currentColor" strokeWidth="3" />
      <path d="M32 3v9M32 52v9M3 32h9M52 32h9" stroke="currentColor" strokeWidth="3" strokeLinecap="round" fill="none" />
      <path d={FLAME_PATH} fill="var(--accent)" />
    </svg>
  );
}

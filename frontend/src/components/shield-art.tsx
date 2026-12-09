import "./shield-art.css";

const base = process.env.NEXT_PUBLIC_BASE_PATH ?? "";

/**
 * The Saq Bol 3D shield: the same picture the wallet SOC shows on every approved
 * transfer, so the site and the SOC share one object. Decorative only.
 */
export function ShieldArt({ size = "md", on = false, className = "" }: { size?: "sm" | "md" | "lg"; on?: boolean; className?: string }) {
  return <span className={`shield-art shield-art-${size} ${className}`.trim()} data-on={on || undefined} aria-hidden="true">
    <img src={`${base}/media/3d/shield.webp`} alt="" width={384} height={384} decoding="async" draggable={false} />
  </span>;
}

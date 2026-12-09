import "./shield-art.css";

const base = process.env.NEXT_PUBLIC_BASE_PATH ?? "";

// Matches the widths in shield-art.css; the browser takes the 1024 px file only when the shield is drawn large.
const sizes = { sm: "72px", md: "128px", lg: "440px" } as const;

/**
 * The Saq Bol 3D shield: the same picture the wallet SOC shows on every approved
 * transfer, so the site and the SOC share one object. Decorative only. The 1024 px file is a
 * Real-ESRGAN x4 upscale of that same 384 px picture, for the /pitch cover on sharp screens.
 */
export function ShieldArt({ size = "md", on = false, className = "" }: { size?: "sm" | "md" | "lg"; on?: boolean; className?: string }) {
  return <span className={`shield-art shield-art-${size} ${className}`.trim()} data-on={on || undefined} aria-hidden="true">
    <img src={`${base}/media/3d/shield.webp`} srcSet={`${base}/media/3d/shield.webp 384w, ${base}/media/3d/shield-1024.webp 1024w`}
      sizes={sizes[size]} alt="" width={384} height={384} decoding="async" draggable={false} />
  </span>;
}

import { srmToHex } from "@/lib/process";

/** A small beer glass filled with the recipe's SRM color (BeerSmith/Brewfather style). */
export function SrmSwatch({ srm, size = 18 }: { srm: string | number | null | undefined; size?: number }) {
  const color = srmToHex(srm);
  if (!color) return null;
  const value = Number(srm).toFixed(1);
  return (
    <svg className="srm-swatch" width={size * 0.8} height={size} viewBox="0 0 16 20" role="img" aria-label={`Color ${value} SRM`}>
      <title>{`${value} SRM`}</title>
      <path d="M2 4 L14 4 L12.6 19 L3.4 19 Z" fill={color} stroke="var(--line-strong, rgba(0,0,0,.35))" strokeWidth="0.8" />
      <path d="M1.6 1.5 Q4 0 6 1.4 Q8 0 10 1.4 Q12 0 14.4 1.5 L14 4.4 L2 4.4 Z" fill="#fffaf0" stroke="var(--line-strong, rgba(0,0,0,.35))" strokeWidth="0.6" />
    </svg>
  );
}

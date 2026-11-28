import { faCommon } from "@/lib/fa/common";

/** `bare` = purely decorative (aria-hidden, no role): use it inside a parent
 *  that already is a live region (role="status" / aria-live) or announces the
 *  state in another way, so nothing is announced twice. */
export default function Spinner({ size = 16, bare = false }: { size?: number; bare?: boolean }) {
  return (
    <span
      {...(bare ? { "aria-hidden": true } : { role: "status", "aria-label": faCommon.loading })}
      style={{ width: size, height: size }}
      className="inline-block shrink-0 border-2 border-line border-t-brand rounded-full animate-spin"
    />
  );
}

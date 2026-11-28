"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import Button from "@/components/ui/Button";
import Select from "@/components/ui/Select";
import { faAdmin } from "@/lib/fa/admin";

// The browser sends the httpOnly fy_admin cookie automatically (same origin),
// and Next.js forwards it to Django. So this component never sees the token.
export default function MatchForm({
  offerId,
  candidates,
}: {
  offerId: string;
  candidates: { id: string; name: string }[];
}) {
  const router = useRouter();
  const [productId, setProductId] = useState("");
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState<"saved" | "ignored" | "error" | null>(null);

  const send = async (body: { offerId: string; productId: string | null; ignore?: boolean }): Promise<void> => {
    setBusy(true);
    setDone(null);
    try {
      const res = await fetch("/api/admin/match", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
      setDone(res.ok ? (body.ignore ? "ignored" : "saved") : "error");
      // reload the server list so the handled row disappears
      if (res.ok) router.refresh();
    } catch {
      setDone("error");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="flex flex-wrap items-center gap-2 mt-3">
      <div className="w-72">
        <Select value={productId} onChange={(e) => setProductId(e.target.value)} ariaLabel={faAdmin.matchLabel}>
          <option value="">{faAdmin.matchPlaceholder}</option>
          {candidates.map((c) => (
            <option key={c.id} value={c.id}>{c.name}</option>
          ))}
        </Select>
      </div>
      <Button
        variant="primary"
        disabled={busy || !productId}
        onClick={() => void send({ offerId, productId })}
      >
        {faAdmin.confirm}
      </Button>
      <Button variant="neutral" disabled={busy} onClick={() => void send({ offerId, productId: null, ignore: true })}>
        {faAdmin.ignore}
      </Button>
      <span role="status" className="text-[13px]">
        {done === "saved" && <span className="text-ok-ink">{faAdmin.saved}</span>}
        {done === "ignored" && <span className="text-muted">{faAdmin.ignored}</span>}
        {done === "error" && <span className="text-danger-ink">{faAdmin.saveError}</span>}
      </span>
    </div>
  );
}

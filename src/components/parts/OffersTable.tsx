import Button from "@/components/ui/Button";
import Badge from "@/components/ui/Badge";
import { faBuild } from "@/lib/fa/build";
import { faPart } from "@/lib/fa/part";
import { formatToman } from "@/lib/format";
import type { OfferRowData } from "@/lib/view-types";

function truncate(s: string, max: number): string {
  return s.length > max ? `${s.slice(0, max)}…` : s;
}

export default function OffersTable({ rows }: { rows: OfferRowData[] }) {
  return (
    <div>
      {rows.map((row) => (
        <div
          key={row.id}
          className="flex flex-col gap-3 md:grid md:grid-cols-[157px_minmax(0,1fr)_minmax(0,181px)] md:gap-4 px-6 py-4 border-b border-divider hover:bg-hover"
        >
          <div>
            <p className="text-base font-bold text-ink leading-7">{row.shopName}</p>
            <p className="text-[13px] text-muted">{row.shopCity}</p>
          </div>
          <div className="min-w-0">
            <p className="text-sm text-ink leading-6 line-clamp-2" dir="auto">{row.title}</p>
            {row.desc && <p className="text-[13px] text-muted">{row.desc}</p>}
            <span className="inline-flex gap-2 mt-1">
              {row.warranty && <Badge variant="warranty">{truncate(row.warranty, 40)}</Badge>}
              {row.estimated && <Badge variant="estimated">{faBuild.estimatedPrice}</Badge>}
            </span>
          </div>
          <div className="flex md:flex-col items-center md:items-end justify-between gap-2">
            <p className={`text-base font-bold ${row.inStock ? "text-ink" : "text-disabled"}`}>
              {formatToman(row.priceToman)}
            </p>
            {row.inStock ? (
              <Button variant="solid-sm" href={row.url} external ariaLabel={faPart.buyFrom(row.shopName)}>
                {faBuild.buy}
              </Button>
            ) : (
              <Button variant="solid-sm" disabled>
                {faBuild.outOfStock}
              </Button>
            )}
          </div>
        </div>
      ))}
    </div>
  );
}

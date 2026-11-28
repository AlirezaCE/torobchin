import Link from "next/link";
import Badge from "@/components/ui/Badge";
import ProductImage from "./ProductImage";
import { fa } from "@/lib/fa";
import { formatToman, toFaDigits } from "@/lib/format";
import type { ProductCardData } from "@/lib/view-types";

export default function ProductCard({ product }: { product: ProductCardData }) {
  return (
    <Link
      href={`/part/${product.id}`}
      className="relative block bg-surface rounded-lg p-[5px] pb-[70px] h-full"
    >
      <ProductImage src={product.imageUrl} alt={product.name} category={product.category} size="md" />
      <div className="mx-auto my-3 px-[7px] text-sm font-bold text-ink leading-6 line-clamp-2" dir="auto">
        {product.name}
      </div>
      {(product.category === "gpu" || product.category === "cpu") && product.perfIndex !== null && (
        <div className="px-[7px] pb-1">
          <Badge>{fa.parts.perfIndex(toFaDigits(Math.round(product.perfIndex)))}</Badge>
        </div>
      )}
      <div className="absolute bottom-8 right-[5px] left-[5px] text-sm font-bold text-ink">
        {fa.parts.from}
        {formatToman(product.priceToman)}
      </div>
      <div className="absolute bottom-2 right-[5px] left-[5px] text-xs text-muted truncate">
        {fa.parts.inShops(toFaDigits(product.offerCount))}
      </div>
    </Link>
  );
}

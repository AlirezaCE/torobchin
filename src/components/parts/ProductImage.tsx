"use client";

// Product photo from the shop. Falls back to the category icon when there is
// no image URL, or when the shop's server refuses to send the image.
import Image from "next/image";
import { useEffect, useRef, useState } from "react";
import CategoryIcon from "@/components/ui/CategoryIcon";
import { isOptimizableImage } from "@/lib/image-hosts";

const BOX = {
  sm: "w-14 h-14",
  md: "h-[176px]",
  lg: "w-[280px] h-[280px]",
} as const;

// rendered width of the tile: 4 / 2 grid columns on listings, fixed 280px on the part page
const SIZES = {
  sm: "56px",
  md: "(min-width: 768px) 260px, 50vw",
  lg: "280px",
} as const;

export default function ProductImage({
  src,
  alt,
  category,
  size,
  priority = false,
}: {
  src: string | null;
  alt: string;
  category: string;
  size: "sm" | "md" | "lg";
  /** above-the-fold hero (part page): preload instead of lazy-loading */
  priority?: boolean;
}) {
  const [failed, setFailed] = useState(false);
  const imgRef = useRef<HTMLImageElement>(null);

  // An image that failed BEFORE hydration fired its error event before React
  // attached onError — look at its final state on mount instead.
  useEffect(() => {
    const img = imgRef.current;
    if (img && img.complete && img.naturalWidth === 0) setFailed(true);
  }, [src]);

  if (!src || failed) return <CategoryIcon category={category} size={size} />;
  const tile = `relative flex items-center justify-center bg-photo rounded-lg overflow-hidden ${BOX[size]}`;
  return (
    // the tile has its own colour (--color-photo) and the photo is multiplied
    // into it, so a pure-white photo background becomes the tile colour
    // instead of glaring on the dark surface
    <div className={tile}>
      {isOptimizableImage(src) ? (
        <Image
          ref={imgRef}
          src={src}
          alt={alt}
          fill
          sizes={SIZES[size]}
          priority={priority}
          onError={() => setFailed(true)}
          className="object-contain mix-blend-multiply"
        />
      ) : (
        // unknown shop host: not in next.config remotePatterns, so next/image
        // would refuse it — show the original as a plain lazy <img>
        // eslint-disable-next-line @next/next/no-img-element
        <img
          ref={imgRef}
          src={src}
          alt={alt}
          loading="lazy"
          decoding="async"
          referrerPolicy="no-referrer"
          onError={() => setFailed(true)}
          className="max-h-full max-w-full object-contain mix-blend-multiply"
        />
      )}
    </div>
  );
}

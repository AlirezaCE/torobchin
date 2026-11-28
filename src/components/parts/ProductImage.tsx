"use client";

// Product photo from the shop. Falls back to the category icon when there is
// no image URL, or when the shop's server refuses to send the image.
import { useEffect, useRef, useState } from "react";
import CategoryIcon from "@/components/ui/CategoryIcon";

const BOX = {
  md: "h-[176px]",
  lg: "w-[280px] h-[280px]",
} as const;

export default function ProductImage({
  src,
  alt,
  category,
  size,
}: {
  src: string | null;
  alt: string;
  category: string;
  size: "md" | "lg";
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
  return (
    // the tile has its own colour (--color-photo) and the photo is multiplied
    // into it, so a pure-white photo background becomes the tile colour
    // instead of glaring on the dark surface
    <div className={`flex items-center justify-center bg-photo rounded-lg overflow-hidden ${BOX[size]}`}>
      {/* eslint-disable-next-line @next/next/no-img-element -- shop images come from many unknown domains; next/image would need every domain in next.config remotePatterns */}
      <img
        ref={imgRef}
        src={src}
        alt={alt}
        loading="lazy"
        referrerPolicy="no-referrer"
        onError={() => setFailed(true)}
        className="max-h-full max-w-full object-contain mix-blend-multiply"
      />
    </div>
  );
}

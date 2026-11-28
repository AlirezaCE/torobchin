"use client";

import { useEffect } from "react";
import { recordRecentPart } from "@/lib/use-recent-parts";
import type { RecentPart } from "@/lib/recent-parts";

/** Renders nothing: records this part page visit for «اخیراً دیده‌ای». */
export default function RecentPartTracker({ part }: { part: RecentPart }) {
  const { id, name, category, imageUrl, priceToman } = part;
  useEffect(() => {
    recordRecentPart({ id, name, category, imageUrl, priceToman });
  }, [id, name, category, imageUrl, priceToman]);
  return null;
}

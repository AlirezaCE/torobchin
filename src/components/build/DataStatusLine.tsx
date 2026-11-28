"use client";

import { useSyncExternalStore } from "react";
import { faBuild } from "@/lib/fa/build";
import { relativeTimeFa, toFaDigits } from "@/lib/format";
import type { DataStatus } from "@/lib/view-types";

const TOROB_NAMES = new Set(["ترب", "torob"]);

// "now" in whole minutes; the line re-renders once a minute.
function subscribe(onChange: () => void): () => void {
  const id = setInterval(onChange, 60_000);
  return () => clearInterval(id);
}
const clientMinute = (): number => Math.floor(Date.now() / 60_000);
const serverMinute = (): null => null;

// Same text on the server and in the hydration pass (fixed time zone), so
// there is no hydration mismatch; the relative «… پیش» text follows right after.
function absoluteTimeFa(date: Date): string {
  try {
    return new Intl.DateTimeFormat("fa-IR", {
      timeZone: "Asia/Tehran",
      month: "long",
      day: "numeric",
      hour: "2-digit",
      minute: "2-digit",
    }).format(date);
  } catch {
    return toFaDigits(date.toISOString().slice(0, 16).replace("T", " "));
  }
}

/** «قیمت‌ها از N فروشگاه • آخرین به‌روزرسانی: …». When every price comes from
 *  one shop named ترب it says «قیمت‌ها از ترب • …» instead of «از ۱ فروشگاه».
 *  `shopNames` = shop names of the parts on screen. */
export default function DataStatusLine({
  dataStatus,
  shopNames = [],
}: {
  dataStatus: DataStatus;
  shopNames?: string[];
}) {
  const minute = useSyncExternalStore(subscribe, clientMinute, serverMinute);
  const updated = dataStatus.updatedAt ? new Date(dataStatus.updatedAt) : null;
  const valid = updated !== null && !Number.isNaN(updated.getTime());
  const ago = !valid
    ? "—"
    : minute === null
      ? absoluteTimeFa(updated)
      : relativeTimeFa(updated, new Date(minute * 60_000));
  const onlyTorob =
    dataStatus.shops === 1 &&
    shopNames.length > 0 &&
    shopNames.every((n) => TOROB_NAMES.has(n.trim().toLowerCase()));
  return (
    <p className="text-[13px] text-muted">
      {onlyTorob ? faBuild.dataStatusTorob(ago) : faBuild.dataStatus(toFaDigits(dataStatus.shops), ago)}
    </p>
  );
}

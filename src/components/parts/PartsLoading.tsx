// Shown while a parts list (filters, sorting, paging) loads from the API. It is
// the Suspense fallback INSIDE /parts/[category] — not a route loading.tsx,
// which would flush a 200 before an unknown category could answer 404.
import Skeleton from "@/components/ui/Skeleton";
import { faLoading } from "@/lib/fa/common";

export default function PartsLoading() {
  return (
    <>
      <p className="text-sm text-muted mb-4" role="status">{faLoading.parts}</p>
      <div className="flex flex-col md:flex-row gap-4 items-start">
        <div className="hidden md:block md:w-[240px] md:shrink-0 bg-surface rounded-lg p-4">
          <Skeleton height={320} />
        </div>
        <div className="flex-1 w-full grid grid-cols-2 md:grid-cols-4 gap-2">
          {Array.from({ length: 8 }, (_, i) => (
            <div key={i} className="bg-surface rounded-lg p-[5px]">
              <Skeleton height={176} />
              <div className="p-2 flex flex-col gap-2">
                <Skeleton height={16} />
                <Skeleton width="60%" height={16} />
              </div>
            </div>
          ))}
        </div>
      </div>
    </>
  );
}

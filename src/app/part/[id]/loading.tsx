// Shown while a single product page loads from the API.
import Container from "@/components/layout/Container";
import Skeleton from "@/components/ui/Skeleton";
import { faLoading } from "@/lib/fa/common";

export default function PartLoading() {
  return (
    <Container>
      <div className="h-[52px]" aria-hidden="true" />
      <p className="text-sm text-muted mb-4" role="status">{faLoading.parts}</p>
      <div className="bg-surface rounded-lg p-6 flex flex-col md:flex-row gap-6">
        <Skeleton width={280} height={280} />
        <div className="flex-1 flex flex-col gap-3">
          <Skeleton width="70%" height={28} />
          <Skeleton width="40%" height={20} />
          <Skeleton width={220} height={96} />
        </div>
      </div>
      <div className="bg-surface rounded-lg p-4 mt-6 mb-8">
        <Skeleton height={200} />
      </div>
    </Container>
  );
}

// Shown instantly while /build waits for the Django API (it can take a few seconds).
import Container from "@/components/layout/Container";
import Skeleton from "@/components/ui/Skeleton";
import Spinner from "@/components/ui/Spinner";
import { faLoading } from "@/lib/fa/common";

export default function BuildLoading() {
  return (
    <Container>
      <div className="h-[52px]" aria-hidden="true" />
      <div className="flex items-center gap-2 mb-4" role="status">
        <Spinner />
        <span className="text-sm text-muted">{faLoading.build}</span>
      </div>
      <div className="flex flex-wrap gap-2 mb-4">
        <Skeleton width={90} height={24} />
        <Skeleton width={90} height={24} />
        <Skeleton width={90} height={24} />
      </div>
      <div className="grid md:grid-cols-3 gap-4">
        {[0, 1, 2].map((i) => (
          <div key={i} className="bg-surface rounded-lg p-4 flex flex-col gap-3">
            <Skeleton width={100} height={24} />
            <Skeleton width="60%" height={28} />
            <Skeleton width="80%" height={16} />
            <Skeleton height={8} />
            <Skeleton height={8} />
            <Skeleton height={80} />
            <Skeleton height={32} />
          </div>
        ))}
      </div>
      <div className="bg-surface rounded-lg p-4 mt-4 mb-8">
        <Skeleton height={220} />
      </div>
    </Container>
  );
}

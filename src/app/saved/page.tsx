import type { Metadata } from "next";
import { Suspense } from "react";
import Container from "@/components/layout/Container";
import Breadcrumbs from "@/components/ui/Breadcrumbs";
import Skeleton from "@/components/ui/Skeleton";
import SavedBuildsClient from "@/components/saved/SavedBuildsClient";
import { faBrand } from "@/lib/fa/common";
import { faSaved } from "@/lib/fa/saved";

// per-browser content (localStorage): nothing here for search engines
export const metadata: Metadata = {
  title: faSaved.pageTitle,
  robots: { index: false, follow: true },
};

export default function SavedPage() {
  return (
    <Container>
      <Breadcrumbs items={[{ label: faBrand, href: "/" }, { label: faSaved.crumb }]} />
      <h1 className="text-xl font-bold text-ink mb-1">{faSaved.pageTitle}</h1>
      <p className="text-sm text-muted mb-4">{faSaved.intro}</p>
      {/* useSearchParams (?compare=…) needs a Suspense boundary */}
      <Suspense fallback={<SavedSkeleton />}>
        <SavedBuildsClient fallback={<SavedSkeleton />} />
      </Suspense>
      <div className="h-8" />
    </Container>
  );
}

function SavedSkeleton() {
  return (
    <div className="grid md:grid-cols-2 xl:grid-cols-3 gap-4" aria-busy="true">
      <Skeleton height={260} />
      <Skeleton height={260} />
    </div>
  );
}

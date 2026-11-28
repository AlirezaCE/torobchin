import type { Metadata } from "next";
import { Suspense } from "react";
import Container from "@/components/layout/Container";
import Breadcrumbs from "@/components/ui/Breadcrumbs";
import Skeleton from "@/components/ui/Skeleton";
import SavedBuildsClient from "@/components/saved/SavedBuildsClient";
import { fa } from "@/lib/fa";

// per-browser content (localStorage): nothing here for search engines
export const metadata: Metadata = {
  title: fa.saved.pageTitle,
  robots: { index: false, follow: true },
};

export default function SavedPage() {
  return (
    <Container>
      <Breadcrumbs items={[{ label: fa.brand, href: "/" }, { label: fa.saved.crumb }]} />
      <h1 className="text-xl font-bold text-ink mb-1">{fa.saved.pageTitle}</h1>
      <p className="text-sm text-muted mb-4">{fa.saved.intro}</p>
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

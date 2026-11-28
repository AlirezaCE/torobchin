import type { Metadata } from "next";
import { Suspense } from "react";
import Container from "@/components/layout/Container";
import Breadcrumbs from "@/components/ui/Breadcrumbs";
import Skeleton from "@/components/ui/Skeleton";
import UpgradeForm from "@/components/upgrade/UpgradeForm";
import { getMeta } from "@/lib/api";
import { faBrand } from "@/lib/fa/common";
import { faUpgrade } from "@/lib/fa/upgrade";
import type { MetaResponse } from "@/lib/view-types";

export const dynamic = "force-dynamic";

export const metadata: Metadata = { title: faUpgrade.crumb, alternates: { canonical: "/upgrade" } };

async function loadMeta(): Promise<MetaResponse | null> {
  try {
    return await getMeta();
  } catch {
    return null; // the form shows faCommon.error
  }
}

// Streams: the heading renders at once, the skeleton shows while /api/meta loads.
async function UpgradeFormWithMeta() {
  const meta = await loadMeta();
  return <UpgradeForm meta={meta} />;
}

export default function UpgradePage() {
  return (
    <Container>
      <Breadcrumbs items={[{ label: faBrand, href: "/" }, { label: faUpgrade.crumb }]} />
      <h1 className="text-xl font-bold text-ink mb-4">{faUpgrade.crumb}</h1>
      <Suspense
        fallback={
          <div className="flex flex-col gap-3" aria-busy="true">
            <Skeleton height={200} />
            <Skeleton height={200} />
          </div>
        }
      >
        <UpgradeFormWithMeta />
      </Suspense>
      <div className="h-8" />
    </Container>
  );
}

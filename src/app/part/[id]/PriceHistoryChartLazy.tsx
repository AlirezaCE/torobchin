"use client";

import dynamic from "next/dynamic";
import Skeleton from "@/components/ui/Skeleton";

// recharts only in the browser (ssr: false must live in a client module)
const PriceHistoryChartLazy = dynamic(() => import("@/components/parts/PriceHistoryChart"), {
  ssr: false,
  loading: () => <Skeleton className="h-60 md:h-80 w-full" />,
});

export default PriceHistoryChartLazy;

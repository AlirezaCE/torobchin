"use client";

// The chart sits below the fold and recharts is heavy: its chunk is requested
// only when the placeholder comes within ROOT_MARGIN of the viewport. The
// placeholder has the chart's height, so nothing jumps when it swaps in.
import { useEffect, useRef, useState, type ComponentProps } from "react";
import dynamic from "next/dynamic";
import Skeleton from "@/components/ui/Skeleton";

const ROOT_MARGIN = "400px 0px";

const BudgetChart = dynamic(() => import("./BudgetChart"), {
  ssr: false,
  loading: () => <Skeleton className="h-60 md:h-72 w-full" />,
});

export default function LazyBudgetChart(props: ComponentProps<typeof BudgetChart>) {
  const ref = useRef<HTMLDivElement>(null);
  const [near, setNear] = useState(false);

  useEffect(() => {
    const el = ref.current;
    if (near || !el) return;
    if (typeof IntersectionObserver === "undefined") {
      setNear(true); // no observer: render at once
      return;
    }
    const io = new IntersectionObserver(
      (entries) => {
        if (entries.some((e) => e.isIntersecting)) {
          setNear(true);
          io.disconnect();
        }
      },
      { rootMargin: ROOT_MARGIN },
    );
    io.observe(el);
    return () => io.disconnect();
  }, [near]);

  if (near) return <BudgetChart {...props} />;
  return (
    <div ref={ref}>
      <Skeleton className="h-60 md:h-72 w-full" />
    </div>
  );
}

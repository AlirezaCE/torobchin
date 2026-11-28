"use client";

// Shown by Next.js when a page throws (for example the Django API is down or
// returned 500). Must be a client component. `reset()` re-renders the page.
import { useEffect } from "react";
import Container from "@/components/layout/Container";
import Card from "@/components/ui/Card";
import Button from "@/components/ui/Button";
import { faBuild } from "@/lib/fa/build";
import { faErrors } from "@/lib/fa/common";

export default function ErrorPage({
  error,
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  useEffect(() => {
    console.error(error); // visible in the browser console for debugging
  }, [error]);

  return (
    <Container>
      <Card large className="mt-10 mb-10 text-center">
        <h1 className="text-xl font-bold text-ink mb-2">{faErrors.title}</h1>
        <p className="text-sm text-muted leading-6 mb-6">{faErrors.body}</p>
        <div className="flex flex-wrap justify-center items-center gap-2">
          <Button variant="primary" onClick={() => reset()}>{faErrors.retry}</Button>
          <Button variant="neutral" href="/">{faBuild.backHome}</Button>
        </div>
      </Card>
    </Container>
  );
}

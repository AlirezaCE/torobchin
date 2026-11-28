// Shown for unknown URLs and whenever a page calls notFound().
import Container from "@/components/layout/Container";
import Card from "@/components/ui/Card";
import Button from "@/components/ui/Button";
import { faBuild } from "@/lib/fa/build";
import { faErrors } from "@/lib/fa/common";

export default function NotFound() {
  return (
    <Container>
      <Card large className="mt-10 mb-10 text-center">
        <p className="text-[40px] font-bold text-brand leading-[1.3]">۴۰۴</p>
        <h1 className="text-xl font-bold text-ink mb-2">{faErrors.notFoundTitle}</h1>
        <p className="text-sm text-muted leading-6 mb-6">{faErrors.notFoundBody}</p>
        <Button variant="primary" href="/">{faBuild.backHome}</Button>
      </Card>
    </Container>
  );
}

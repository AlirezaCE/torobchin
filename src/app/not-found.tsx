// Shown for unknown URLs and whenever a page calls notFound().
import Container from "@/components/layout/Container";
import Card from "@/components/ui/Card";
import Button from "@/components/ui/Button";
import { fa } from "@/lib/fa";

export default function NotFound() {
  return (
    <Container>
      <Card large className="mt-10 mb-10 text-center">
        <p className="text-[40px] font-bold text-brand leading-[1.3]">۴۰۴</p>
        <h1 className="text-xl font-bold text-ink mb-2">{fa.errors.notFoundTitle}</h1>
        <p className="text-sm text-muted leading-6 mb-6">{fa.errors.notFoundBody}</p>
        <Button variant="primary" href="/">{fa.build.backHome}</Button>
      </Card>
    </Container>
  );
}

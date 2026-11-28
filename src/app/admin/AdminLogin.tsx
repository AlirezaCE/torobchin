// Plain HTML form (no JavaScript needed). It posts to /admin/session.
import Container from "@/components/layout/Container";
import Card from "@/components/ui/Card";
import Button from "@/components/ui/Button";
import { fa } from "@/lib/fa";

export default function AdminLogin({ error }: { error: boolean }) {
  return (
    <Container>
      <Card large className="max-w-sm mx-auto my-10">
        <h1 className="text-xl font-bold text-ink mb-4">{fa.admin.loginTitle}</h1>
        <form method="post" action="/admin/session" className="flex flex-col gap-3">
          <input
            type="password"
            name="token"
            required
            autoComplete="current-password"
            aria-label={fa.admin.tokenLabel}
            placeholder={fa.admin.tokenLabel}
            className="h-10 w-full rounded-lg border border-line bg-surface px-3 text-sm text-ink"
          />
          <Button variant="primary" type="submit" fullWidth>
            {fa.admin.login}
          </Button>
          {error && <p className="text-sm text-danger-ink">{fa.admin.wrongToken}</p>}
        </form>
      </Card>
    </Container>
  );
}

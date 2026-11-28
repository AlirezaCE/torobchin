// Plain HTML form (no JavaScript needed). It posts to /admin/session.
import Container from "@/components/layout/Container";
import Card from "@/components/ui/Card";
import Button from "@/components/ui/Button";
import { faAdmin } from "@/lib/fa/admin";

export default function AdminLogin({ error }: { error: boolean }) {
  return (
    <Container>
      <Card large className="max-w-sm mx-auto my-10">
        <h1 className="text-xl font-bold text-ink mb-4">{faAdmin.loginTitle}</h1>
        <form method="post" action="/admin/session" className="flex flex-col gap-3">
          <input
            type="password"
            name="token"
            required
            autoComplete="current-password"
            aria-label={faAdmin.tokenLabel}
            placeholder={faAdmin.tokenLabel}
            className="h-10 w-full rounded-lg border border-line bg-surface px-3 text-sm text-ink"
          />
          <Button variant="primary" type="submit" fullWidth>
            {faAdmin.login}
          </Button>
          {error && <p className="text-sm text-danger-ink">{faAdmin.wrongToken}</p>}
        </form>
      </Card>
    </Container>
  );
}

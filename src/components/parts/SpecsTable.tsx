import type { SpecRow } from "@/lib/view-types";

export default function SpecsTable({ rows }: { rows: SpecRow[] }) {
  return (
    <table className="w-full text-sm">
      <tbody>
        {rows.map((row) => (
          <tr key={row.key} className="border-b border-divider">
            <td className="py-2 text-muted w-40 align-top">{row.key}</td>
            <td className="py-2 text-ink" dir="auto">{row.value}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

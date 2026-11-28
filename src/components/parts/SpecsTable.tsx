import type { SpecRow } from "@/lib/view-types";

export default function SpecsTable({ rows }: { rows: SpecRow[] }) {
  return (
    <table className="w-full text-sm">
      <tbody>
        {rows.map((row) => (
          <tr key={row.key} className="border-b border-divider">
            <th scope="row" className="py-2 pe-4 text-muted font-normal w-40 align-top text-start">
              {row.key}
            </th>
            {/* <bdi> keeps a Latin value (a chip name, a socket) on the start
                side like every other row instead of jumping to the far edge */}
            <td className="py-2 text-ink text-start">
              <bdi>{row.value}</bdi>
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

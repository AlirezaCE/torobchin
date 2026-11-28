import { Check, AlertTriangle } from "lucide-react";

export default function CompatChecklist({ items }: { items: { ok: boolean; text: string }[] }) {
  return (
    <ul className="flex flex-col gap-2">
      {items.map((item, i) => (
        <li key={i} className="flex gap-2 text-sm">
          {item.ok ? (
            <Check size={16} className="text-ok shrink-0 mt-1" />
          ) : (
            <AlertTriangle size={16} className="text-warn-ink shrink-0 mt-1" />
          )}
          <span className="text-ink">{item.text}</span>
        </li>
      ))}
    </ul>
  );
}

import { MonitorPlay, Cpu, CircuitBoard, MemoryStick, PlugZap, Box, HardDrive, Fan } from "lucide-react";
import type { ComponentType } from "react";

const ICONS: Record<string, ComponentType<{ size?: number | string; className?: string }>> = {
  gpu: MonitorPlay,
  cpu: Cpu,
  motherboard: CircuitBoard,
  ram: MemoryStick,
  psu: PlugZap,
  case: Box,
  ssd: HardDrive,
  cooler: Fan,
};

const SIZES = {
  sm: { box: "w-10 h-10", icon: 20 },
  md: { box: "h-[176px]", icon: 48 },
  lg: { box: "w-[280px] h-[280px]", icon: 96 },
} as const;

export default function CategoryIcon({
  category,
  size = "sm",
}: {
  category: string;
  size?: "sm" | "md" | "lg";
}) {
  const Icon = ICONS[category] ?? Box;
  const s = SIZES[size];
  return (
    <div className={`flex items-center justify-center bg-subtle rounded-lg ${s.box}`}>
      <Icon size={s.icon} className="text-muted" />
    </div>
  );
}

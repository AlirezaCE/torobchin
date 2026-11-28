export default function Skeleton({
  width,
  height,
  className = "",
}: {
  width?: number | string;
  height?: number | string;
  className?: string;
}) {
  const style: Record<string, number | string> = {};
  if (width !== undefined) style.width = width;
  if (height !== undefined) style.height = height;
  return <span aria-hidden="true" style={style} className={`block bg-subtle rounded animate-pulse ${className}`} />;
}

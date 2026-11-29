import { cx } from "./ui";

const MARKS = new Set(["espressif", "nordic", "nxp", "raspberrypi", "st"]);

export function VendorLogo({ id, name, size = 20, className }: { id: string; name: string; size?: number; className?: string }) {
  if (!MARKS.has(id)) {
    return <span className={cx("font-semibold tracking-[-0.01em]", className)}>{name}</span>;
  }
  return (
    <span className={cx("inline-flex items-center gap-2", className)}>
      <span
        aria-hidden
        className="inline-block flex-none bg-current"
        style={{
          width: size,
          height: size,
          maskImage: `url(/vendors/${id}.svg)`,
          WebkitMaskImage: `url(/vendors/${id}.svg)`,
          maskSize: "contain",
          WebkitMaskSize: "contain",
          maskRepeat: "no-repeat",
          WebkitMaskRepeat: "no-repeat",
        }}
      />
      <span className="font-semibold tracking-[-0.01em]">{name}</span>
    </span>
  );
}

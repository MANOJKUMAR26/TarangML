import { useEffect, useState, type HTMLAttributes } from "react";

export const EASE_OUT = [0.2, 0, 0, 1] as const;
export const DURATION = { fast: 0.12, base: 0.18, slow: 0.24 } as const;
export const TWEEN = { duration: DURATION.base, ease: EASE_OUT } as const;
export const SPRING = TWEEN;
export const SOFT_SPRING = TWEEN;

export function Reveal({ order: _order, ...props }: HTMLAttributes<HTMLDivElement> & { order?: number }) {
  return <div {...props} />;
}

export function useDelayed(active: boolean, delay = 180) {
  const [shown, setShown] = useState(false);
  useEffect(() => {
    if (!active) {
      setShown(false);
      return;
    }
    const t = setTimeout(() => setShown(true), delay);
    return () => clearTimeout(t);
  }, [active, delay]);
  return shown;
}

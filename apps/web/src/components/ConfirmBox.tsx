import { type ReactNode, type RefObject, useEffect, useRef } from "react";

/**
 * Inline confirmation: takes the focus when it opens (the box, not its button, so a held Enter cannot
 * confirm), Escape closes it and the focus goes back to `returnTo`. The opener is passed in rather than read
 * from activeElement: a button disabled while its request runs has already lost the focus by then.
 */
export function ConfirmBox({
  role,
  label,
  onClose,
  returnTo,
  children,
}: {
  role: "dialog" | "group";
  label: string;
  onClose: () => void;
  returnTo: RefObject<HTMLButtonElement | null>;
  children: ReactNode;
}) {
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => {
    box.current?.focus();
    return () => returnTo.current?.focus();
  }, [returnTo]);
  return (
    <div
      ref={box}
      role={role}
      aria-label={label}
      tabIndex={-1}
      className="space-y-2 rounded-lg border border-accent p-3 outline-none"
      onKeyDown={(e) => {
        if (e.key === "Escape") onClose();
      }}
    >
      {children}
    </div>
  );
}

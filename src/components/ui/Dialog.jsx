"use client";

import Overlay from "./Overlay";

/**
 * Centred modal. Traps focus, closes on Escape, locks page scroll and gives focus back when it closes.
 *
 *   <Dialog open={open} onClose={() => setOpen(false)} title="Cancel this booking?" footer={<Button>...</Button>}>
 *     ...
 *   </Dialog>
 *
 * Props: open, onClose, title, description, hideTitle, size ("sm" | "md" | "lg"), dismissible, footer, className.
 * Put data-autofocus on the element that should get focus first (otherwise the panel itself does).
 */
export default function Dialog(props) {
  return <Overlay {...props} placement="center" />;
}

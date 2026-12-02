"use client";

import Overlay from "./Overlay";

/** Bottom sheet on phones, centred dialog from 640px up. Same props and behaviour as Dialog. Use it for pickers and short forms. */
export default function Sheet(props) {
  return <Overlay {...props} placement="sheet" />;
}

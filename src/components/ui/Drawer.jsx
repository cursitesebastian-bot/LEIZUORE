"use client";

import Overlay from "./Overlay";

/** Side panel on the right (tall bottom sheet on phones) for filters. Same props and behaviour as Dialog. */
export default function Drawer(props) {
  return <Overlay {...props} placement="drawer" />;
}

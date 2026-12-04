"use client";
import { usePathname } from "next/navigation";

// The organizer area is its own app: no site navbar or footer there. /host/<slug> stays a public page.
const HOST_AREA = /^\/host(\/(dashboard|onboarding|scan|events|listings)(\/|$)|\/?$)/;

export default function SiteChrome({ navbar, footer, children }) {
  if (HOST_AREA.test(usePathname() ?? "")) return <main id="main" tabIndex={-1}>{children}</main>;
  return (
    <>
      {navbar}
      <main id="main" tabIndex={-1}>{children}</main>
      {footer}
    </>
  );
}

import { Suspense } from "react";
import HostDraftPage from "@/components/HostDraftPage";

async function NewListing({ searchParams }) {
  const { host } = await searchParams;
  return <HostDraftPage hostId={typeof host === "string" ? host : undefined} />;
}
export default function Page({ searchParams }) {
  return <Suspense fallback={<p>Loading…</p>}><NewListing searchParams={searchParams} /></Suspense>;
}

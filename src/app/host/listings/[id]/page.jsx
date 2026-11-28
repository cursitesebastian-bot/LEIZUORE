import { Suspense } from "react";
import HostDraftPage from "@/components/HostDraftPage";
async function Listing({ params }) { const { id } = await params; return <HostDraftPage id={id} />; }
export default function Page({ params }) { return <Suspense fallback={<p>Loading draft…</p>}><Listing params={params} /></Suspense>; }

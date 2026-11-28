import { Suspense } from "react";
import PublicHostPage from "@/components/PublicHostPage";
async function Host({ params }) { const { slug } = await params; return <PublicHostPage slug={slug} />; }
export default function Page({ params }) { return <Suspense fallback={<p>Loading host…</p>}><Host params={params} /></Suspense>; }

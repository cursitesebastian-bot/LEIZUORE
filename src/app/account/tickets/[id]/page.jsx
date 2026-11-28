import { Suspense } from "react";
import TicketsPage from "@/components/TicketsPage";
async function Ticket({ params }) { const { id } = await params; return <TicketsPage id={id} />; }
export default function Page({ params }) { return <Suspense fallback={<p>Loading your ticket…</p>}><Ticket params={params} /></Suspense>; }

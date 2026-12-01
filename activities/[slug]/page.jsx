import { Suspense } from "react";
import ListingDetailPage from "@/components/ListingDetailPage";

async function Listing({ params }) {
  const { slug } = await params;
  return <ListingDetailPage slug={slug} category="activities" />;
}

export default function Page({ params }) {
  return <Suspense fallback={<p>Loading listing…</p>}><Listing params={params} /></Suspense>;
}
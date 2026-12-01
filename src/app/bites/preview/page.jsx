import { notFound } from "next/navigation";
import BitesPreview from "@/components/BitesPreview";

export default function PreviewPage() {
  if (process.env.NODE_ENV !== "development") notFound();
  return <BitesPreview />;
}

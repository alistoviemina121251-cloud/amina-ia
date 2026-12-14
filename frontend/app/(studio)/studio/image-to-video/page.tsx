import type { Metadata } from "next";
import { UpcomingView } from "@/features/upcoming/UpcomingView";

export const metadata: Metadata = { title: "Image to Video" };

export default function Page() {
  return <UpcomingView page="imageToVideo" phase="later" />;
}

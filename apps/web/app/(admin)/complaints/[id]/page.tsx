import { ComplaintDetailView } from "@/features/complaints/complaint-detail-view";

export default function ComplaintDetailPage({
  params,
}: {
  params: { id: string };
}) {
  return <ComplaintDetailView complaintId={params.id} />;
}

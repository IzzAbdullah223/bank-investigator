import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { CaseView } from "@/components/case-view";
import { getAlert } from "@/lib/api";
import { truthAbout } from "@/lib/truth";

export const metadata: Metadata = { title: "Case | Bank investigator" };

export default async function CasePage({ params, searchParams }: PageProps<"/alerts/[id]">) {
  const id = Number((await params).id);
  const alert = Number.isInteger(id) && id > 0 ? await getAlert(id) : null;
  if (!alert) notFound();

  return (
    <main className="mx-auto w-full max-w-7xl px-4 py-6 sm:px-6">
      <Link href="/alerts" className="text-sm text-link underline-offset-4 hover:underline">All cases</Link>
      <h1 className="mt-1 text-4xl font-semibold">{alert.customer.name_en} <span lang="ar" dir="rtl" className="text-3xl text-muted">{alert.customer.name_ar}</span></h1>
      <p className="mt-1 text-muted">Account <span className="font-mono text-ink">{alert.account_id}</span>. Flagged for {alert.reason}</p>
      <CaseView alert={alert} startReplay={(await searchParams).replay === "1"} truth={alert.decisions.length > 0 ? truthAbout(id) : null} />
    </main>
  );
}

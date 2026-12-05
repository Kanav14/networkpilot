import Link from "next/link";
import { Suspense } from "react";
import { ArrowLeft } from "lucide-react";
import { ContactView } from "./contact-view";

export default function ContactPage() {
  return (
    <Suspense
      fallback={
        <div className="mx-auto max-w-6xl">
          <Link href="/contacts" className="inline-flex items-center gap-1 text-sm text-muted-foreground hover:text-foreground">
            <ArrowLeft className="size-4" /> Contacts
          </Link>
          <div className="mt-8 text-sm text-muted-foreground">Loading…</div>
        </div>
      }
    >
      <ContactView />
    </Suspense>
  );
}

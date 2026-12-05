import Link from "next/link";

export default function NotFound() {
  return (
    <div className="mx-auto max-w-md py-24 text-center">
      <h1 className="text-xl font-semibold">Page not found</h1>
      <Link href="/" className="mt-6 inline-block rounded-md border px-4 py-2 text-sm hover:bg-accent">Back to the dashboard</Link>
    </div>
  );
}

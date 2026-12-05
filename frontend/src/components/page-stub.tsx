export function PageStub({ title, description, milestone }: { title: string; description: string; milestone: string }) {
  return (
    <div className="mx-auto max-w-5xl">
      <h1 className="text-xl font-semibold tracking-tight">{title}</h1>
      <p className="mt-1 text-sm text-muted-foreground">{description}</p>
      <div className="mt-8 rounded-xl border border-dashed p-10 text-center text-sm text-muted-foreground">
        Not built yet. Arrives in {milestone}.
      </div>
    </div>
  );
}

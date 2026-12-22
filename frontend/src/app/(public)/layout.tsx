export default function PublicLayout({ children }: { children: React.ReactNode }) {
  return (
    <div className="mx-auto min-h-screen max-w-xl px-4 py-6">
      {children}
      <p className="mt-10 text-caption text-muted">
        Fictional demo company. Prices are indicative reference values.
      </p>
    </div>
  );
}

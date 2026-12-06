import type { ReactNode } from "react";

// A simple centred card for loading and problem messages.
export default function Notice({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <main className="center-screen">
      <section className="card">
        <h1>{title}</h1>
        {children && <p className="muted">{children}</p>}
      </section>
    </main>
  );
}

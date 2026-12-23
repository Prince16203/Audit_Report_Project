import Link from "next/link";

const CARDS = [
  { href: "/env", title: "Environment", text: "Quarterly environment audits against the COC Environment Manual." },
  { href: "/hs", title: "Health & Safety", text: "Quarterly H&S audits against the COC Health & Safety Manual." },
];

export default function Home() {
  return (
    <div>
      <h1 className="text-2xl font-semibold">Audit Report Platform</h1>
      <p className="mt-1 text-slate-600">Choose a module to open or start an audit.</p>
      <div className="mt-6 grid gap-4 sm:grid-cols-2">
        {CARDS.map((c) => (
          <Link
            key={c.href}
            href={c.href}
            className="rounded-lg border border-slate-200 bg-white p-5 shadow-sm hover:border-slate-400"
          >
            <h2 className="text-lg font-semibold">{c.title}</h2>
            <p className="mt-1 text-sm text-slate-600">{c.text}</p>
          </Link>
        ))}
      </div>
    </div>
  );
}
import Link from "next/link";

export default function NotFound() {
  return (
    <div className="wrap">
      <div className="card pad">
        <h1>That page is not on ValueLens</h1>
        <p><Link href="/">Return to the lists</Link></p>
      </div>
    </div>
  );
}

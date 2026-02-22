import Link from 'next/link';

export default function PublicPage() {
  return (
    <main style={{ padding: '2rem', maxWidth: '56rem', margin: '0 auto' }}>
      <h1 style={{ marginBottom: '0.75rem' }}>Public Experience</h1>
      <p style={{ marginBottom: '1.5rem' }}>
        The public experience page is not implemented in this demo.
      </p>
      <div style={{ display: 'flex', gap: '0.75rem', flexWrap: 'wrap' }}>
        <Link href="/login">Back to Login</Link>
        <Link href="/enterprise">Go to Enterprise</Link>
      </div>
    </main>
  );
}

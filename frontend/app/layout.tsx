import React from 'react';
import '@/styles/globals.css';

export const metadata = {
  title: 'Northstar Access Studio',
  description: 'Food Access Intervention Planning Platform',
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}

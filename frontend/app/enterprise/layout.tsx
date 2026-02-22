import React from 'react';

export const metadata = {
  title: 'Northstar Access Studio - Enterprise',
  description: 'Food Access Intervention Planning Platform',
};

export default function EnterpriseLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return <>{children}</>;
}

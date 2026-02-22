'use client';

import React, { useEffect, useState } from 'react';
import { useRouter } from 'next/navigation';
import { WizardProvider } from '@/lib/wizardContext';
import { WizardContainer } from '@/components/wizard/WizardContainer';
import { Button } from '@/components/ui/Button';
import { isAuthenticated, getCurrentUser, removeAuthToken } from '@/lib/auth';
import { User } from '@/types';

export default function EnterprisePage() {
  const router = useRouter();
  const [isReady, setIsReady] = useState(false);
  const [user, setUser] = useState<User | null>(null);

  useEffect(() => {
    const authenticated = isAuthenticated();
    if (!authenticated) {
      router.replace('/login');
      setIsReady(true);
      return;
    }

    setUser(getCurrentUser());
    setIsReady(true);
  }, [router]);

  const handleLogout = () => {
    removeAuthToken();
    router.replace('/login');
  };

  // Keep initial server and client render the same to avoid hydration mismatch.
  if (!isReady || !user) {
    return null;
  }

  return (
    <WizardProvider>
      <div className="enterprise-layout">
        <header className="enterprise-header">
          <div className="enterprise-header-left">
            <div className="enterprise-logo">
              Northstar Access Studio
            </div>
            <span className="text-sm text-gray-500">|</span>
            <span className="text-sm text-gray-600">Enterprise</span>
          </div>
          <div className="enterprise-user">
            <span className="enterprise-user-email">{user?.email}</span>
            <Button variant="ghost" size="small" onClick={handleLogout}>
              Sign Out
            </Button>
          </div>
        </header>

        <main className="enterprise-main">
          <WizardContainer />
        </main>
      </div>
    </WizardProvider>
  );
}

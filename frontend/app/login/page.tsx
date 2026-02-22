'use client';

import React, { useState } from 'react';
import { useRouter } from 'next/navigation';
import { loginUser } from '@/lib/auth';
import { Button } from '@/components/ui/Button';
import { Card } from '@/components/ui/Card';

export default function LoginPage() {
  const router = useRouter();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [experience, setExperience] = useState('enterprise');
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState('');

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setIsLoading(true);
    setError('');

    // Call backend login API
    const result = await loginUser(
      email || 'demo@example.com',
      password || 'password',
      experience
    );

    setIsLoading(false);

    if (!result.success) {
      setError(result.error || 'Login failed');
      return;
    }

    // Redirect based on experience
    if (experience === 'enterprise') {
      router.push('/enterprise');
    } else {
      router.push('/public');
    }
  };

  return (
    <div className="login-container">
      <div className="login-wrapper">
        <div className="login-brand">
          <h1>Northstar Access Studio</h1>
          <p>Food Access Intervention Planning Platform</p>
        </div>

        <Card className="login-card">
          <h2>Sign In</h2>
          <p className="login-subtitle">Demo mode - accept any credentials</p>

          {error && <div className="login-error">{error}</div>}

          <form onSubmit={handleSubmit} className="login-form">
            <div className="form-group">
              <label htmlFor="email">Email</label>
              <input
                id="email"
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="Enter any email"
                required
              />
            </div>

            <div className="form-group">
              <label htmlFor="password">Password</label>
              <input
                id="password"
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="Enter any password"
                required
              />
            </div>

            <div className="form-group">
              <label htmlFor="experience">Experience</label>
              <select
                id="experience"
                value={experience}
                onChange={(e) => setExperience(e.target.value)}
              >
                <option value="enterprise">Enterprise - Northstar Access Studio</option>
                <option value="public">Public - General Access</option>
              </select>
            </div>

            <Button
              type="submit"
              variant="primary"
              size="large"
              isLoading={isLoading}
              fullWidth
            >
              Sign In
            </Button>
          </form>
        </Card>

        <p className="login-footer">
          © 2024 Northstar Access Studio. All rights reserved.
        </p>
      </div>
    </div>
  );
}

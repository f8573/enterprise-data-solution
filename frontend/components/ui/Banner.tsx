import React from 'react';
import { cn } from '@/lib/utils';

interface BannerProps {
  children: React.ReactNode;
  variant?: 'info' | 'warning' | 'success';
  className?: string;
}

export function Banner({
  children,
  variant = 'info',
  className,
}: BannerProps) {
  return (
    <div className={cn('banner', `banner-${variant}`, className)}>
      {children}
    </div>
  );
}

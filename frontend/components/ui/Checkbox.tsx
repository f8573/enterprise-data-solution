'use client';

import React from 'react';
import { cn } from '@/lib/utils';

interface CheckboxProps {
  id: string;
  label?: string;
  checked: boolean;
  onChange: (checked: boolean) => void;
  description?: string;
  disabled?: boolean;
}

export function Checkbox({
  id,
  label,
  checked,
  onChange,
  description,
  disabled = false,
}: CheckboxProps) {
  return (
    <label
      htmlFor={id}
      className={cn(
        'checkbox-wrapper',
        disabled && 'opacity-50 cursor-not-allowed'
      )}
    >
      <input
        id={id}
        type="checkbox"
        checked={checked}
        onChange={(e) => onChange(e.target.checked)}
        disabled={disabled}
        className="checkbox-input"
      />
      <div style={{ display: 'flex', flexDirection: 'column' }}>
        {label && <span className="checkbox-label">{label}</span>}
        {description && (
          <span style={{ fontSize: '0.875rem', color: '#64748b', marginTop: '0.25rem' }}>
            {description}
          </span>
        )}
      </div>
    </label>
  );
}

'use client';

import React from 'react';
import { Map } from './Map';
import { MINNESOTA_CENTER, TWIN_CITIES_BOUNDS } from '@/lib/utils';
import { City } from '@/types';

interface MinnesotaMapProps {
  selectedCity?: City | null;
  showTwinCitiesOverlay?: boolean;
  className?: string;
  height?: string | number;
}

export function MinnesotaMap({
  selectedCity,
  showTwinCitiesOverlay = false,
  className = '',
  height = '100%',
}: MinnesotaMapProps) {
  const center = selectedCity?.center || MINNESOTA_CENTER;
  const zoom = selectedCity ? 10 : 6;
  const bounds = selectedCity?.bounds;

  return (
    <div className={className} style={{ height, width: '100%', position: 'relative' }}>
      <Map
        center={center}
        zoom={zoom}
        bounds={bounds}
        restrictToMinnesota={true}
        showTwinCitiesOverlay={showTwinCitiesOverlay}
      >
        {/* Additional layers can be added here */}
      </Map>
      
      {/* Legend */}
      {showTwinCitiesOverlay && (
        <div
          style={{
            position: 'absolute',
            right: '1rem',
            bottom: '1rem',
            background: '#fff',
            borderRadius: '0.5rem',
            boxShadow: '0 4px 6px -1px rgb(0 0 0 / 0.1)',
            padding: '0.75rem',
            fontSize: '0.875rem',
          }}
        >
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
            <div
              style={{
                width: '1rem',
                height: '1rem',
                backgroundColor: 'rgb(59 130 246 / 0.2)',
                border: '2px dashed #3b82f6',
              }}
            />
            <span style={{ color: '#334155' }}>Twin Cities Metro (Transit Data Available)</span>
          </div>
        </div>
      )}
    </div>
  );
}

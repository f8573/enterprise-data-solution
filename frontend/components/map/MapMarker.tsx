'use client';

import React, { useEffect, useRef } from 'react';
import maplibregl from 'maplibre-gl';

interface MapMarkerProps {
  map: maplibregl.Map;
  position: [number, number];
  color?: string;
  onClick?: () => void;
  popup?: string | React.ReactNode;
}

export function MapMarker({
  map,
  position,
  color = '#2563eb',
  onClick,
  popup,
}: MapMarkerProps) {
  const markerRef = useRef<maplibregl.Marker | null>(null);

  useEffect(() => {
    if (!map) return;

    const el = document.createElement('div');
    el.className = 'map-marker';
    el.style.width = '24px';
    el.style.height = '24px';
    el.style.backgroundColor = color;
    el.style.borderRadius = '50%';
    el.style.border = '3px solid white';
    el.style.boxShadow = '0 2px 4px rgba(0,0,0,0.3)';
    el.style.cursor = onClick ? 'pointer' : 'default';

    markerRef.current = new maplibregl.Marker({ element: el })
      .setLngLat(position)
      .addTo(map);

    if (onClick) {
      el.addEventListener('click', onClick);
    }

    if (popup) {
      const popupContent = typeof popup === 'string' 
        ? popup 
        : '<div id="popup-content"></div>';
      
      const popupInstance = new maplibregl.Popup({ offset: 25 })
        .setHTML(popupContent);
      
      markerRef.current.setPopup(popupInstance);
    }

    return () => {
      if (markerRef.current) {
        markerRef.current.remove();
        markerRef.current = null;
      }
    };
  }, [map, position, color, onClick, popup]);

  return null;
}

'use client';

import React, { useEffect, useRef, useState } from 'react';
import maplibregl from 'maplibre-gl';
import 'maplibre-gl/dist/maplibre-gl.css';
import { MINNESOTA_CENTER, MINNESOTA_BOUNDS, TWIN_CITIES_BOUNDS } from '@/lib/utils';

interface MapProps {
  center?: [number, number];
  zoom?: number;
  bounds?: [number, number, number, number];
  children?: React.ReactNode;
  onClick?: (lngLat: [number, number]) => void;
  className?: string;
  restrictToMinnesota?: boolean;
  showTwinCitiesOverlay?: boolean;
}

function isWebGLAvailable(): boolean {
  if (typeof window === 'undefined') {
    return true;
  }

  try {
    const canvas = document.createElement('canvas');
    return Boolean(
      canvas.getContext('webgl2') ||
      canvas.getContext('webgl') ||
      canvas.getContext('experimental-webgl')
    );
  } catch {
    return false;
  }
}

export function Map({
  center = MINNESOTA_CENTER,
  zoom = 6,
  bounds,
  children,
  onClick,
  className = '',
  restrictToMinnesota = true,
  showTwinCitiesOverlay = false,
}: MapProps) {
  const mapContainer = useRef<HTMLDivElement>(null);
  const map = useRef<maplibregl.Map | null>(null);
  const [isLoaded, setIsLoaded] = useState(false);
  const [mapError, setMapError] = useState<string | null>(null);

  useEffect(() => {
    if (!mapContainer.current || map.current) return;

    if (!isWebGLAvailable()) {
      setMapError('Map rendering is not supported in this browser/device.');
      return;
    }

    try {
      map.current = new maplibregl.Map({
        container: mapContainer.current,
        style: {
          version: 8,
          sources: {
            'osm': {
              type: 'raster',
              tiles: ['https://tile.openstreetmap.org/{z}/{x}/{y}.png'],
              tileSize: 256,
              attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
            },
          },
          layers: [
            {
              id: 'osm',
              type: 'raster',
              source: 'osm',
            },
          ],
        },
        center,
        zoom,
        maxBounds: restrictToMinnesota ? MINNESOTA_BOUNDS : undefined,
      });
    } catch (_error) {
      setMapError('Map initialization failed. Please check browser graphics settings.');
      return;
    }

    map.current.addControl(new maplibregl.NavigationControl(), 'top-right');
    if (typeof document !== 'undefined' && document.fullscreenEnabled) {
      map.current.addControl(new maplibregl.FullscreenControl(), 'top-right');
    }
    map.current.addControl(new maplibregl.ScaleControl({ unit: 'imperial' }), 'bottom-left');

    map.current.on('load', () => {
      setIsLoaded(true);
      map.current?.resize();

      // Add Twin Cities metro overlay if requested
      if (showTwinCitiesOverlay) {
        map.current?.addSource('twin-cities-metro', {
          type: 'geojson',
          data: {
            type: 'Feature',
            properties: {},
            geometry: {
              type: 'Polygon',
              coordinates: [[
                [TWIN_CITIES_BOUNDS[0], TWIN_CITIES_BOUNDS[1]],
                [TWIN_CITIES_BOUNDS[2], TWIN_CITIES_BOUNDS[1]],
                [TWIN_CITIES_BOUNDS[2], TWIN_CITIES_BOUNDS[3]],
                [TWIN_CITIES_BOUNDS[0], TWIN_CITIES_BOUNDS[3]],
                [TWIN_CITIES_BOUNDS[0], TWIN_CITIES_BOUNDS[1]],
              ]],
            },
          },
        });

        map.current?.addLayer({
          id: 'twin-cities-fill',
          type: 'fill',
          source: 'twin-cities-metro',
          paint: {
            'fill-color': '#2563eb',
            'fill-opacity': 0.1,
          },
        });

        map.current?.addLayer({
          id: 'twin-cities-border',
          type: 'line',
          source: 'twin-cities-metro',
          paint: {
            'line-color': '#2563eb',
            'line-width': 2,
            'line-dasharray': [3, 3],
          },
        });
      }
    });

    map.current.on('error', (event) => {
      const message = (event as { error?: { message?: string } }).error?.message || '';
      if (/unsupported|webgl|initialize/i.test(message)) {
        setMapError('Map rendering failed in this browser. Try enabling hardware acceleration.');
      }
    });

    if (onClick) {
      map.current.on('click', (e) => {
        onClick([e.lngLat.lng, e.lngLat.lat]);
      });
    }

    const handleResize = () => {
      map.current?.resize();
    };
    window.addEventListener('resize', handleResize);

    let resizeObserver: ResizeObserver | null = null;
    if (typeof ResizeObserver !== 'undefined' && mapContainer.current) {
      resizeObserver = new ResizeObserver(() => {
        map.current?.resize();
      });
      resizeObserver.observe(mapContainer.current);
    }

    return () => {
      window.removeEventListener('resize', handleResize);
      resizeObserver?.disconnect();
      map.current?.remove();
      map.current = null;
    };
  }, []);

  // Update center/zoom when props change
  useEffect(() => {
    if (map.current && isLoaded) {
      map.current.setCenter(center);
      map.current.setZoom(zoom);
    }
  }, [center, zoom, isLoaded]);

  // Fit to bounds if provided
  useEffect(() => {
    if (map.current && isLoaded && bounds) {
      map.current.fitBounds(bounds, { padding: 50 });
    }
  }, [bounds, isLoaded]);

  if (mapError) {
    return (
      <div
        className={className}
        style={{
          width: '100%',
          height: '100%',
          border: '1px solid #e2e8f0',
          borderRadius: '0.5rem',
          backgroundColor: '#f8fafc',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          padding: '1rem',
          textAlign: 'center',
          color: '#475569',
          fontSize: '0.9rem',
        }}
      >
        {mapError}
      </div>
    );
  }

  return (
    <div className={className} style={{ width: '100%', height: '100%', position: 'relative' }}>
      <div ref={mapContainer} style={{ position: 'absolute', inset: 0 }} />
      {isLoaded && children}
    </div>
  );
}

// Hook to access the map instance from child components
export function useMap() {
  // This would be implemented with a context if needed
  return null;
}

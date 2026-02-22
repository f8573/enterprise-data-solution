'use client';

import React, { useState, useEffect } from 'react';
import { useWizard } from '@/lib/wizardContext';
import { Select } from '@/components/ui/Select';
import { Banner } from '@/components/ui/Banner';
import { MinnesotaMap } from '@/components/map/MinnesotaMap';
import { City } from '@/types';
import { getAuthToken } from '@/lib/auth';

export function LocationStep() {
  const { state, setLocation } = useWizard();
  const [cities, setCities] = useState<City[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    // Fetch Minnesota cities with auth token
    const token = getAuthToken();
    
    fetch('/api/enterprise/locations/cities', {
      headers: token ? { 'Authorization': `Bearer ${token}` } : {},
    })
      .then(res => {
        if (res.status === 401) {
          throw new Error('Please log in first');
        }
        return res.json();
      })
      .then(data => {
        if (data.success) {
          setCities(data.data.cities);
        } else {
          setError(data.error || 'Failed to load cities');
        }
        setLoading(false);
      })
      .catch(err => {
        setError(err.message || 'Failed to load cities');
        setLoading(false);
      });
  }, []);

  const cityOptions = [
    { value: '', label: 'Select a city...' },
    ...cities.map(city => ({
      value: city.id,
      label: city.isTwinCitiesMetro ? `📍 ${city.name} (Metro)` : city.name,
    })),
  ];

  const selectedCity = cities.find(c => c.id === state.location.city?.id);
  const isMetro = selectedCity?.isTwinCitiesMetro ?? false;

  const handleCityChange = (cityId: string) => {
    const city = cities.find(c => c.id === cityId) || null;
    setLocation({ city });
  };

  if (error) {
    return (
      <div className="location-step">
        <div className="location-controls">
          <Banner variant="error">
            {error}
          </Banner>
          <a href="/login" className="text-blue-600 hover:underline mt-4 inline-block">
            Go to Login →
          </a>
        </div>
      </div>
    );
  }

  return (
    <div className="location-step">
      <div className="location-controls">
        <div>
          <Select
            id="state"
            label="State"
            value="minnesota"
            options={[{ value: 'minnesota', label: 'Minnesota' }]}
            onChange={() => {}}
            disabled
          />
        </div>

        <div>
          <Select
            id="city"
            label="City"
            value={state.location.city?.id || ''}
            options={cityOptions}
            onChange={handleCityChange}
            disabled={loading}
            placeholder="Select a city..."
          />
        </div>

        <Banner variant="info">
          <strong>Minnesota Only:</strong> This tool is currently restricted to Minnesota, 
          with detailed transit operations available only in the Twin Cities metro region.
        </Banner>

        {selectedCity && !isMetro && (
          <Banner variant="warning">
            <strong>Note:</strong> Transit scenarios will use drive-only routing; 
            Metro Transit GTFS data is limited to the Twin Cities.
          </Banner>
        )}

        {selectedCity && isMetro && (
          <Banner variant="success">
            <strong>Transit Data Available:</strong> This city is in the Twin Cities metro 
            region. Detailed transit routing and GTFS data will be used.
          </Banner>
        )}
      </div>

      <div className="location-map-container">
        <MinnesotaMap
          selectedCity={selectedCity}
          showTwinCitiesOverlay={true}
          className="w-full h-full"
        />
      </div>
    </div>
  );
}

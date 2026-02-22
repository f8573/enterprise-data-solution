'use client';

import React from 'react';
import { useWizard } from '@/lib/wizardContext';
import { Select } from '@/components/ui/Select';
import { Checkbox } from '@/components/ui/Checkbox';
import { Banner } from '@/components/ui/Banner';

const DEMAND_INTENSITY_OPTIONS = [
  { value: 'conservative', label: 'Conservative - Lower visit rates' },
  { value: 'typical', label: 'Typical - Average demand patterns' },
  { value: 'high', label: 'High Need - Elevated visit rates' },
];

const COVERAGE_FOCUS_OPTIONS = [
  { value: 'nearby', label: 'Nearby neighborhoods only' },
  { value: 'include_isolated', label: 'Include isolated & distant households' },
];

export function SimulationSetupStep() {
  const { state, setSimulationSetup } = useWizard();
  const { simulationSetup, location, suggestedFacilities } = state;

  const isMetro = location.city?.isTwinCitiesMetro ?? false;
  const acceptedFacilities = suggestedFacilities.filter(f => f.accepted);
  const modeMixTotal =
    simulationSetup.modeMix.drive +
    simulationSetup.modeMix.transit +
    simulationSetup.modeMix.walk +
    simulationSetup.modeMix.delivery;

  const handleModeMixChange = (mode: keyof typeof simulationSetup.modeMix, value: number) => {
    setSimulationSetup({
      ...simulationSetup,
      modeMix: {
        ...simulationSetup.modeMix,
        [mode]: value,
      },
    });
  };

  return (
    <div className="simulation-setup-step">
      <h2 className="text-xl font-semibold mb-2">Simulate demand and routing over 12 months</h2>
      
      <div className="mb-6">
        <p className="text-gray-600">
          Selected city: <strong>{location.city?.name}</strong>
          <br />
          Simulation period: <strong>365 days</strong> starting from{' '}
          {new Date().toLocaleDateString()}
          {acceptedFacilities.length > 0 && (
            <>
              <br />
              Facilities in play:{' '}
              <strong>{acceptedFacilities.length} new + existing facilities</strong>
            </>
          )}
        </p>
      </div>

      <div className="simulation-config-grid">
        <div className="config-section">
          <h3>Demand Model Intensity</h3>
          <p>Scales probabilistic visit rates</p>
          
          <div className="mt-4">
            <Select
              id="demand-intensity"
              label="Intensity Level"
              value={simulationSetup.demandIntensity}
              options={DEMAND_INTENSITY_OPTIONS}
              onChange={(v) => setSimulationSetup({ 
                ...simulationSetup, 
                demandIntensity: v as typeof simulationSetup.demandIntensity 
              })}
            />
          </div>
        </div>

        <div className="config-section">
          <h3>Coverage Focus</h3>
          <p>Define the geographic scope of the simulation</p>
          
          <div className="mt-4">
            <Select
              id="coverage-focus"
              label="Coverage Area"
              value={simulationSetup.coverageFocus}
              options={COVERAGE_FOCUS_OPTIONS}
              onChange={(v) => setSimulationSetup({ 
                ...simulationSetup, 
                coverageFocus: v as typeof simulationSetup.coverageFocus 
              })}
            />
          </div>
        </div>

        <div className="config-section">
          <h3>Mode Mix</h3>
          <p>
            Adjust the transportation mode distribution.
            {!isMetro && (
              <span className="block mt-2 text-amber-600">
                Note: Transit is disabled outside Twin Cities metro.
              </span>
            )}
          </p>
          
          <div className="mode-mix-controls mt-4">
            {Object.entries(simulationSetup.modeMix).map(([mode, value]) => (
              <div key={mode} className="mode-mix-item">
                <span className="mode-mix-label capitalize">{mode}</span>
                <input
                  type="range"
                  min={0}
                  max={100}
                  value={value}
                  onChange={(e) => handleModeMixChange(
                    mode as keyof typeof simulationSetup.modeMix, 
                    Number(e.target.value)
                  )}
                  className="mode-mix-slider"
                  disabled={mode === 'transit' && !isMetro}
                />
                <span className="mode-mix-value">{value}%</span>
              </div>
            ))}
          </div>
        </div>

        <div className="config-section">
          <h3>Explanation</h3>
          <p className="text-sm text-gray-600">
            The simulation will:
          </p>
          <ul className="text-sm text-gray-600 list-disc pl-5 mt-2 space-y-1">
            <li>Generate synthetic individuals in &quot;interested&quot; areas based on need and accessibility</li>
            <li>Include both local and farther/isolated areas to reflect regional draw</li>
            <li>Model daily demand patterns over the full 365-day period</li>
            <li>Calculate optimal routing based on selected mode mix</li>
          </ul>
        </div>
      </div>

      <Banner variant="info" className="mt-6">
        <strong>Ready to simulate:</strong> This will run a 365-day probabilistic simulation 
        for {location.city?.name} with {simulationSetup.demandIntensity} demand intensity 
        and {isMetro ? 'full' : 'drive-only'} routing.
      </Banner>

      {modeMixTotal === 0 && (
        <Banner variant="warning" className="mt-4">
          <strong>Invalid mode mix:</strong> At least one transportation mode must be above 0%.
        </Banner>
      )}

      {!isMetro && (
        <Banner variant="warning" className="mt-4">
          <strong>Transit modeling limited:</strong> Detailed transit schedules are only 
          available for the Twin Cities metro; this scenario will use road and delivery routing.
        </Banner>
      )}
    </div>
  );
}

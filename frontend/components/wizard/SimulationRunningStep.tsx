'use client';

import React, { useEffect, useState } from 'react';
import { useWizard } from '@/lib/wizardContext';
import { Banner } from '@/components/ui/Banner';
import { Button } from '@/components/ui/Button';
import {
  SimulationResults,
  SimulationSetup,
  SuggestedFacility,
  Facility,
} from '@/types';

// ---------- seeded PRNG (Mulberry32) so results are deterministic per run ----------
function mulberry32(seed: number) {
  return () => {
    seed |= 0; seed = (seed + 0x6d2b79f5) | 0;
    let t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

function seededGauss(rng: () => number): number {
  // Box-Muller transform
  const u1 = rng();
  const u2 = rng();
  return Math.sqrt(-2 * Math.log(u1 || 1e-10)) * Math.cos(2 * Math.PI * u2);
}

// ---------- synthetic data generator ----------

function generateSyntheticResults(
  setup: SimulationSetup,
  facilities: SuggestedFacility[],
  isMetro: boolean,
  cityName: string,
  days: number,
): SimulationResults {
  const seed = cityName.split('').reduce((a, c) => a + c.charCodeAt(0), 0);
  const rng = mulberry32(seed);

  const intensityMultiplier =
    setup.demandIntensity === 'conservative' ? 0.7
    : setup.demandIntensity === 'high' ? 1.3
    : 1.0;

  const facilityCount = Math.max(facilities.filter(f => f.accepted).length, 1);
  const baseDailyPerFacility = (isMetro ? 85 : 55) * intensityMultiplier;
  const baseDailyTotal = baseDailyPerFacility * facilityCount;

  // --- daily visits (365 days) with day-of-week + seasonal patterns ---
  const startDate = new Date();
  const dailyVisits: number[] = [];

  for (let d = 0; d < days; d++) {
    const date = new Date(startDate);
    date.setDate(date.getDate() + d);
    const dow = date.getDay(); // 0=Sun ... 6=Sat
    const month = date.getMonth(); // 0-based

    // weekend drop
    const dowFactor = (dow === 0 || dow === 6) ? 0.65 : 1.0;
    // seasonal: higher in winter (Nov-Feb), lower in summer (Jun-Aug)
    const seasonFactor =
      [11, 0, 1].includes(month) ? 1.20
      : [5, 6, 7].includes(month) ? 0.88
      : 1.0;

    const mean = baseDailyTotal * dowFactor * seasonFactor;
    const noise = seededGauss(rng) * mean * 0.15;
    dailyVisits.push(Math.max(0, Math.round(mean + noise)));
  }

  // weekly aggregation
  const weeklyVisits: number[] = [];
  for (let i = 0; i < days; i += 7) {
    weeklyVisits.push(dailyVisits.slice(i, i + 7).reduce((a, b) => a + b, 0));
  }

  // --- mode shares (normalised from user sliders) ---
  const modeTotal = setup.modeMix.drive + setup.modeMix.transit + setup.modeMix.walk + setup.modeMix.delivery || 100;
  const driveShare = setup.modeMix.drive / modeTotal;
  const transitShare = isMetro ? setup.modeMix.transit / modeTotal : 0;
  const deliveryShare = setup.modeMix.delivery / modeTotal;

  // --- routing KPIs ---
  const avgTripLength = isMetro ? 3.4 + rng() * 2.0 : 7.0 + rng() * 4.0;
  const avgSpeed = isMetro ? 18 : 32; // mph
  const avgTravelTime = Math.round((avgTripLength / avgSpeed) * 60);
  const routeCoverage = Math.min(0.95, 0.60 + facilityCount * 0.08 + rng() * 0.05);

  // --- equity KPIs driven by coverage focus & facility count ---
  const blockGroupsTotal = isMetro ? 48 + Math.round(rng() * 12) : 25 + Math.round(rng() * 10);
  const baseServedRatio = setup.coverageFocus === 'include_isolated' ? 0.78 : 0.65;
  const servedRatio = Math.min(0.97, baseServedRatio + facilityCount * 0.04 + rng() * 0.05);
  const blockGroupsServed = Math.round(blockGroupsTotal * servedRatio);

  const ruralTotal = isMetro ? 8 + Math.round(rng() * 6) : 18 + Math.round(rng() * 8);
  const ruralServedRatio = setup.coverageFocus === 'include_isolated'
    ? Math.min(0.92, 0.55 + facilityCount * 0.06 + rng() * 0.08)
    : Math.min(0.80, 0.35 + facilityCount * 0.05 + rng() * 0.06);
  const ruralServed = Math.round(ruralTotal * ruralServedRatio);

  // --- local / regional demand split ---
  const localDemand = isMetro ? 68 : 58;
  const regionalDemand = 100 - localDemand;

  // build facilities list for results
  const resultFacilities: Facility[] = facilities
    .filter(f => f.accepted)
    .map(f => ({
      id: f.id,
      name: f.name,
      type: f.type,
      location: f.location,
      capacity: f.estimatedCapacity,
      isExisting: false,
    }));

  const now = new Date().toISOString();

  return {
    run: {
      id: `synth-${seed}`,
      status: 'completed',
      progress: 100,
      createdAt: now,
      completedAt: now,
    },
    facilities: resultFacilities,
    demand: {
      dailyVisits,
      weeklyVisits,
      localDemand,
      regionalDemand,
    },
    routing: {
      avgTripLength: parseFloat(avgTripLength.toFixed(1)),
      avgTravelTime,
      routeCoverage: parseFloat(routeCoverage.toFixed(2)),
      transitShare: isMetro ? parseFloat(transitShare.toFixed(2)) : undefined,
      driveShare: parseFloat(driveShare.toFixed(2)),
      deliveryShare: parseFloat(deliveryShare.toFixed(2)),
    },
    equity: {
      highNeedBlockGroupsServed: blockGroupsServed,
      highNeedBlockGroupsTotal: blockGroupsTotal,
      ruralIsolatedServed: ruralServed,
      ruralIsolatedTotal: ruralTotal,
    },
    demandDensityGeoJSON: null,
    routesGeoJSON: null,
  };
}

// ---------- component ----------

export function SimulationRunningStep() {
  const { state, setSimulationRun, setSimulationResults, goToStep } = useWizard();
  const { simulationSetup, location, suggestedFacilities } = state;
  const [progress, setProgress] = useState(0);

  useEffect(() => {
    const isMetro = location.city?.isTwinCitiesMetro ?? false;
    const cityName = location.city?.name ?? 'Unknown';

    // Animate progress bar over ~2.5 s, then deliver results
    const steps = [10, 25, 45, 65, 80, 92, 100];
    let idx = 0;
    let done = false;
    const interval = setInterval(() => {
      if (idx < steps.length) {
        setProgress(steps[idx]);
        idx++;
      }
      if (idx >= steps.length && !done) {
        done = true;
        clearInterval(interval);

        // Generate synthetic results
        const results = generateSyntheticResults(
          simulationSetup,
          suggestedFacilities,
          isMetro,
          cityName,
          365,
        );

        setSimulationRun({
          id: results.run.id,
          status: 'completed',
          progress: 100,
          createdAt: results.run.createdAt,
          completedAt: results.run.completedAt,
        });

        setSimulationResults(results);
        goToStep('results');
      }
    }, 350);

    return () => clearInterval(interval);
  }, []);

  return (
    <div className="simulation-running-step">
      <div className="simulation-progress">
        <div className="loading-spinner mx-auto mb-6" style={{ width: '3rem', height: '3rem' }} />

        <h2 className="text-xl font-semibold mb-2">Running 365-day simulation...</h2>
        <p className="text-gray-600 mb-6">
          Simulating demand and routing for {location.city?.name}.
          This may take a few moments.
        </p>

        <div className="simulation-progress-bar">
          <div
            className="simulation-progress-fill"
            style={{ width: `${progress}%`, transition: 'width 0.3s ease' }}
          />
        </div>

        <p className="simulation-progress-status">
          {progress}% complete
        </p>

        <div className="mt-8 text-sm text-gray-500">
          <p>Configuration:</p>
          <ul className="list-disc pl-5 mt-2 space-y-1 text-left max-w-md mx-auto">
            <li>Demand intensity: {simulationSetup.demandIntensity}</li>
            <li>Coverage focus: {simulationSetup.coverageFocus.replace('_', ' ')}</li>
            <li>
              Mode mix: Drive {simulationSetup.modeMix.drive}%, Transit {simulationSetup.modeMix.transit}%, Walk {simulationSetup.modeMix.walk}%, Delivery {simulationSetup.modeMix.delivery}%
            </li>
          </ul>
        </div>
      </div>
    </div>
  );
}

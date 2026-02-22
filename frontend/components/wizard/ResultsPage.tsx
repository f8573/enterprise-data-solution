'use client';

import React, { useState } from 'react';
import { useWizard } from '@/lib/wizardContext';
import { Button } from '@/components/ui/Button';
import { Banner } from '@/components/ui/Banner';
import { MinnesotaMap } from '@/components/map/MinnesotaMap';
import { formatNumber, formatDate } from '@/lib/utils';
import { SimulationResults } from '@/types';

type ResultsTab = 'map' | 'demand' | 'routing' | 'equity';

export function ResultsPage() {
  const { state, goToStep } = useWizard();
  const { simulationResults: results, location, simulationRun } = state;
  
  const [activeTab, setActiveTab] = useState<ResultsTab>('map');

  const isMetro = location.city?.isTwinCitiesMetro ?? false;

  if (!results) {
    return (
      <div className="text-center py-12">
        <p>No simulation results available.</p>
        <Button onClick={() => goToStep('simulation_setup')} className="mt-4">
          Back to Simulation Setup
        </Button>
      </div>
    );
  }

  const { demand, routing, equity } = results;

  const avgDailyVisits = demand.dailyVisits.length > 0
    ? Math.round(demand.dailyVisits.reduce((a, b) => a + b, 0) / demand.dailyVisits.length)
    : 0;
  const totalVisits = demand.dailyVisits.reduce((a, b) => a + b, 0);

  const handleDownloadReport = () => {
    alert('Report download would start here (PDF/CSV)');
  };

  const handleAdjustAndRerun = () => {
    goToStep('simulation_setup');
  };

  return (
    <div className="results-layout">
      <div className="results-sidebar">
        <h3 className="font-semibold mb-4">Scenario Info</h3>
        
        <div className="space-y-3 text-sm">
          <div>
            <span className="text-gray-600">Location:</span>
            <p className="font-medium">{location.city?.name}</p>
          </div>
          <div>
            <span className="text-gray-600">Facilities:</span>
            <p className="font-medium">{results.facilities.length} sites</p>
          </div>
          <div>
            <span className="text-gray-600">Simulation days:</span>
            <p className="font-medium">{demand.dailyVisits.length}</p>
          </div>
        </div>

        <div className="mt-6 pt-6 border-t border-gray-200 space-y-3">
          <Button onClick={handleDownloadReport} variant="outline" fullWidth>
            Download Report (PDF/CSV)
          </Button>
          <Button onClick={handleAdjustAndRerun} variant="secondary" fullWidth>
            Adjust and Rerun
          </Button>
        </div>
      </div>

      <div className="results-content">
        <div className="results-tabs">
          <button
            className={`results-tab ${activeTab === 'map' ? 'active' : ''}`}
            onClick={() => setActiveTab('map')}
          >
            Map
          </button>
          <button
            className={`results-tab ${activeTab === 'demand' ? 'active' : ''}`}
            onClick={() => setActiveTab('demand')}
          >
            Demand & Interest
          </button>
          <button
            className={`results-tab ${activeTab === 'routing' ? 'active' : ''}`}
            onClick={() => setActiveTab('routing')}
          >
            Routing Efficiency
          </button>
          <button
            className={`results-tab ${activeTab === 'equity' ? 'active' : ''}`}
            onClick={() => setActiveTab('equity')}
          >
            Equity & Reach
          </button>
        </div>

        <div className="results-tab-content">
          {activeTab === 'map' && (
            <div>
              <h3 className="font-semibold mb-4">Scenario Map</h3>
              
              {!isMetro && (
                <Banner variant="warning" className="mb-4">
                  Detailed transit modeling is only available for the Twin Cities metro; 
                  this scenario uses road and delivery routing.
                </Banner>
              )}

              <div className="results-map-container">
                <MinnesotaMap
                  selectedCity={location.city}
                  showTwinCitiesOverlay={true}
                  className="w-full h-full"
                />
              </div>

              <div className="mt-4 grid grid-cols-3 gap-4 text-sm">
                <div className="bg-gray-50 p-3 rounded">
                  <span className="text-gray-600">Facilities shown:</span>
                  <p className="font-semibold">{results.facilities.length} sites</p>
                </div>
                <div className="bg-gray-50 p-3 rounded">
                  <span className="text-gray-600">Coverage area:</span>
                  <p className="font-semibold">{location.city?.name} region</p>
                </div>
                <div className="bg-gray-50 p-3 rounded">
                  <span className="text-gray-600">Routing modes:</span>
                  <p className="font-semibold">
                    {isMetro ? 'Drive + Transit + Walk + Delivery' : 'Drive + Delivery'}
                  </p>
                </div>
              </div>
            </div>
          )}

          {activeTab === 'demand' && (
            <div>
              <h3 className="font-semibold mb-4">Demand & Interest Over 365 Days</h3>
              
              <div className="results-metrics-grid">
                <div className="metric-card">
                  <h4>Average Daily Visits</h4>
                  <div className="metric-value">{formatNumber(avgDailyVisits)}</div>
                  <div className="metric-subtext">Across all facilities</div>
                </div>
                <div className="metric-card">
                  <h4>Total Annual Visits</h4>
                  <div className="metric-value">{formatNumber(totalVisits)}</div>
                  <div className="metric-subtext">Projected for 365 days</div>
                </div>
                <div className="metric-card">
                  <h4>Local Demand Share</h4>
                  <div className="metric-value">{demand.localDemand}%</div>
                  <div className="metric-subtext">Within {location.city?.name}</div>
                </div>
                <div className="metric-card">
                  <h4>Regional Demand Share</h4>
                  <div className="metric-value">{demand.regionalDemand}%</div>
                  <div className="metric-subtext">From outside immediate city</div>
                </div>
              </div>
            </div>
          )}

          {activeTab === 'routing' && (
            <div>
              <h3 className="font-semibold mb-4">Routing Efficiency</h3>
              
              <div className="results-metrics-grid">
                <div className="metric-card">
                  <h4>Average Trip Length</h4>
                  <div className="metric-value">{routing.avgTripLength} mi</div>
                  <div className="metric-subtext">One-way distance</div>
                </div>
                <div className="metric-card">
                  <h4>Average Travel Time</h4>
                  <div className="metric-value">{routing.avgTravelTime} min</div>
                  <div className="metric-subtext">Door-to-door</div>
                </div>
                <div className="metric-card">
                  <h4>Route Coverage</h4>
                  <div className="metric-value">{(routing.routeCoverage * 100).toFixed(0)}%</div>
                  <div className="metric-subtext">Of target area served</div>
                </div>
              </div>

              <div className="grid grid-cols-2 gap-6 mt-6">
                <div className="bg-gray-50 p-6 rounded-lg">
                  <h4 className="font-medium mb-4">Mode Distribution</h4>
                  <div className="space-y-3">
                    {isMetro && routing.transitShare !== undefined && (
                      <div>
                        <div className="flex justify-between text-sm mb-1">
                          <span>Transit</span>
                          <span className="font-medium">{(routing.transitShare * 100).toFixed(0)}%</span>
                        </div>
                        <div className="h-2 bg-gray-200 rounded-full overflow-hidden">
                          <div 
                            className="h-full bg-green-500"
                            style={{ width: `${routing.transitShare * 100}%` }}
                          />
                        </div>
                      </div>
                    )}
                    <div>
                      <div className="flex justify-between text-sm mb-1">
                        <span>Drive</span>
                        <span className="font-medium">{(routing.driveShare * 100).toFixed(0)}%</span>
                      </div>
                      <div className="h-2 bg-gray-200 rounded-full overflow-hidden">
                        <div 
                          className="h-full bg-blue-500"
                          style={{ width: `${routing.driveShare * 100}%` }}
                        />
                      </div>
                    </div>
                    <div>
                      <div className="flex justify-between text-sm mb-1">
                        <span>Delivery</span>
                        <span className="font-medium">{(routing.deliveryShare * 100).toFixed(0)}%</span>
                      </div>
                      <div className="h-2 bg-gray-200 rounded-full overflow-hidden">
                        <div 
                          className="h-full bg-purple-500"
                          style={{ width: `${routing.deliveryShare * 100}%` }}
                        />
                      </div>
                    </div>
                  </div>
                </div>

                <div className="bg-gray-50 p-6 rounded-lg">
                  <h4 className="font-medium mb-4">Route Characteristics</h4>
                  <ul className="space-y-3 text-sm">
                    <li className="flex justify-between">
                      <span className="text-gray-600">Primary mode:</span>
                      <span className="font-medium">
                        {routing.driveShare > 0.5 ? 'Drive' : isMetro && routing.transitShare && routing.transitShare > 0.2 ? 'Transit' : 'Mixed'}
                      </span>
                    </li>
                    <li className="flex justify-between">
                      <span className="text-gray-600">Avg trip efficiency:</span>
                      <span className="font-medium">
                        {(routing.avgTripLength / routing.avgTravelTime * 60).toFixed(1)} mph
                      </span>
                    </li>
                    <li className="flex justify-between">
                      <span className="text-gray-600">Network type:</span>
                      <span className="font-medium">
                        {isMetro ? 'Metro Transit + Road' : 'State Road Network'}
                      </span>
                    </li>
                  </ul>
                </div>
              </div>
            </div>
          )}

          {activeTab === 'equity' && (
            <div>
              <h3 className="font-semibold mb-4">Equity & Reach</h3>
              
              <div className="results-metrics-grid">
                <div className="metric-card">
                  <h4>High-Need Communities Served</h4>
                  <div className="metric-value">
                    {equity.highNeedBlockGroupsServed} / {equity.highNeedBlockGroupsTotal}
                  </div>
                  <div className="metric-subtext">
                    {((equity.highNeedBlockGroupsServed / equity.highNeedBlockGroupsTotal) * 100).toFixed(0)}% coverage
                  </div>
                </div>
                <div className="metric-card">
                  <h4>Rural/Isolated Communities</h4>
                  <div className="metric-value">
                    {equity.ruralIsolatedServed} / {equity.ruralIsolatedTotal}
                  </div>
                  <div className="metric-subtext">
                    {((equity.ruralIsolatedServed / equity.ruralIsolatedTotal) * 100).toFixed(0)}% reached
                  </div>
                </div>
                <div className="metric-card">
                  <h4>Equity Score</h4>
                  <div className="metric-value">
                    {(((equity.highNeedBlockGroupsServed / equity.highNeedBlockGroupsTotal) + 
                       (equity.ruralIsolatedServed / equity.ruralIsolatedTotal)) / 2 * 100).toFixed(0)}%
                  </div>
                  <div className="metric-subtext">Overall equity metric</div>
                </div>
              </div>

              <div className="bg-gray-50 p-6 rounded-lg mt-6">
                <h4 className="font-medium mb-4">Equity Breakdown</h4>
                
                <div className="space-y-6">
                  <div>
                    <div className="flex justify-between text-sm mb-2">
                      <span>High-need block groups</span>
                      <span className="font-medium">
                        {equity.highNeedBlockGroupsServed} served
                      </span>
                    </div>
                    <div className="h-4 bg-gray-200 rounded-full overflow-hidden">
                      <div 
                        className="h-full bg-green-500"
                        style={{ 
                          width: `${(equity.highNeedBlockGroupsServed / equity.highNeedBlockGroupsTotal) * 100}%` 
                        }}
                      />
                    </div>
                    <p className="text-xs text-gray-500 mt-1">
                      {equity.highNeedBlockGroupsTotal - equity.highNeedBlockGroupsServed} areas remain underserved
                    </p>
                  </div>

                  <div>
                    <div className="flex justify-between text-sm mb-2">
                      <span>Rural/isolated communities</span>
                      <span className="font-medium">
                        {equity.ruralIsolatedServed} reached
                      </span>
                    </div>
                    <div className="h-4 bg-gray-200 rounded-full overflow-hidden">
                      <div 
                        className="h-full bg-amber-500"
                        style={{ 
                          width: `${(equity.ruralIsolatedServed / equity.ruralIsolatedTotal) * 100}%` 
                        }}
                      />
                    </div>
                    <p className="text-xs text-gray-500 mt-1">
                      {equity.ruralIsolatedTotal - equity.ruralIsolatedServed} communities lack access
                    </p>
                  </div>
                </div>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

'use client';

import React, { useState } from 'react';
import { useWizard } from '@/lib/wizardContext';
import { Checkbox } from '@/components/ui/Checkbox';
import { Slider } from '@/components/ui/Slider';
import { Select } from '@/components/ui/Select';
import { Button } from '@/components/ui/Button';
import { Banner } from '@/components/ui/Banner';
import { MinnesotaMap } from '@/components/map/MinnesotaMap';
import { FacilityType, SuggestedFacility } from '@/types';
import { getAuthToken } from '@/lib/auth';

const FACILITY_TYPE_OPTIONS: { value: FacilityType; label: string }[] = [
  { value: 'distribution_center', label: 'Distribution Centers' },
  { value: 'food_bank', label: 'Community Food Banks' },
  { value: 'mobile_hub', label: 'Pop-up/Mobile Hubs' },
];

const BUDGET_OPTIONS = [
  { value: 'low', label: 'Low Budget' },
  { value: 'medium', label: 'Medium Budget' },
  { value: 'high', label: 'High Budget' },
];

export function SiteSuggestionStep() {
  const { state, setSitingConfig, setSuggestedFacilities, updateSuggestedFacility } = useWizard();
  const { location, sitingConfig, suggestedFacilities } = state;
  
  const [isRunning, setIsRunning] = useState(false);
  const [hasRun, setHasRun] = useState(suggestedFacilities.length > 0);
  const [error, setError] = useState<string | null>(null);

  const isMetro = location.city?.isTwinCitiesMetro ?? false;

  const handleFacilityTypeChange = (type: FacilityType, checked: boolean) => {
    const currentTypes = sitingConfig.facilityTypes;
    const newTypes = checked
      ? [...currentTypes, type]
      : currentTypes.filter(t => t !== type);
    
    setSitingConfig({
      ...sitingConfig,
      facilityTypes: newTypes,
    });
  };

  const handleRunAnalysis = async () => {
    setIsRunning(true);
    setError(null);
    
    try {
      const token = getAuthToken();
      const response = await fetch('/api/enterprise/advisor/suggest-sites', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          ...(token ? { 'Authorization': `Bearer ${token}` } : {}),
        },
        body: JSON.stringify({
          cityId: location.city?.id,
          cityName: location.city?.name,
          config: sitingConfig,
        }),
      });

      const data = await response.json();

      if (!data.success) {
        throw new Error(data.error || 'Failed to generate site suggestions');
      }

      // Map response to frontend format
      const suggestions: SuggestedFacility[] = data.data.suggestions.map((s: any) => ({
        id: s.id,
        name: s.name,
        type: s.type,
        location: s.location,
        locationLabel: s.locationLabel || null,
        nearestRoad: s.nearestRoad || null,
        nearestStop: s.nearestStop || null,
        capacity: s.capacity,
        isExisting: s.is_existing || s.isExisting || false,
        coverageScore: s.coverage_score ?? s.coverageScore ?? 0,
        equityScore: s.equity_score ?? s.equityScore ?? 0,
        estimatedCapacity: s.estimated_capacity ?? s.estimatedCapacity ?? 0,
        accepted: s.accepted,
      }));

      setSuggestedFacilities(suggestions);
      setHasRun(true);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'An error occurred');
    } finally {
      setIsRunning(false);
    }
  };

  return (
    <div className="siting-step">
      <div className="siting-controls">
        <div className="config-section">
          <h3>Facility Types to Suggest</h3>
          <div className="flex flex-col gap-3 mt-4">
            {FACILITY_TYPE_OPTIONS.map(option => (
              <Checkbox
                key={option.value}
                id={`facility-type-${option.value}`}
                label={option.label}
                checked={sitingConfig.facilityTypes.includes(option.value)}
                onChange={(checked) => handleFacilityTypeChange(option.value, checked)}
              />
            ))}
          </div>
        </div>

        <div className="config-section">
          <h3>Constraints</h3>
          
          <div className="mt-4">
            <Slider
              label="Maximum New Sites"
              value={sitingConfig.maxNewSites}
              min={1}
              max={10}
              onChange={(v) => setSitingConfig({ ...sitingConfig, maxNewSites: v })}
            />
          </div>

          <div className="mt-4">
            <Select
              id="budget"
              label="Budget Level"
              value={sitingConfig.budgetLevel}
              options={BUDGET_OPTIONS}
              onChange={(v) => setSitingConfig({ 
                ...sitingConfig, 
                budgetLevel: v as 'low' | 'medium' | 'high' 
              })}
            />
          </div>
        </div>

        <div className="config-section">
          <h3>Equity & Coverage Preferences</h3>
          
          <div className="flex flex-col gap-3 mt-4">
            <Checkbox
              id="prioritize-high-need"
              label="Prioritize high-need neighborhoods"
              description="Uses need_score to weight recommendations"
              checked={sitingConfig.prioritizeHighNeed}
              onChange={(checked) => setSitingConfig({ 
                ...sitingConfig, 
                prioritizeHighNeed: checked 
              })}
            />
            
            <Checkbox
              id="prioritize-transit"
              label="Prioritize transit-accessible areas"
              description={isMetro 
                ? 'Active for Twin Cities metro' 
                : 'Only active for Twin Cities metro (disabled)'}
              checked={sitingConfig.prioritizeTransitAccess}
              onChange={(checked) => setSitingConfig({ 
                ...sitingConfig, 
                prioritizeTransitAccess: checked 
              })}
              disabled={!isMetro}
            />
            
            <Checkbox
              id="include-rural"
              label="Include rural and isolated communities"
              description="Weights distant/low-density block groups more heavily"
              checked={sitingConfig.includeRuralIsolated}
              onChange={(checked) => setSitingConfig({ 
                ...sitingConfig, 
                includeRuralIsolated: checked 
              })}
            />
          </div>
        </div>

        {error && (
          <Banner variant="error">
            {error}
          </Banner>
        )}

        {!hasRun && (
          <Button
            onClick={handleRunAnalysis}
            isLoading={isRunning}
            disabled={sitingConfig.facilityTypes.length === 0}
            fullWidth
          >
            Run Siting Analysis
          </Button>
        )}

        {hasRun && (
          <div className="siting-results">
            <h3 className="font-semibold mb-4">Suggested Locations</h3>
            <div className="suggestion-list">
              {suggestedFacilities.map(facility => (
                <div
                  key={facility.id}
                  className={`suggestion-item ${facility.accepted ? 'accepted' : ''}`}
                >
                  <div className="suggestion-info">
                    <h4>{facility.name}</h4>
                    <p>{FACILITY_TYPE_OPTIONS.find(t => t.value === facility.type)?.label}</p>
                    {(facility as any).locationLabel && (
                      <p className="text-xs text-gray-500">
                        {(facility as any).nearestStop
                          ? <>Near transit: {(facility as any).nearestStop}</>
                          : (facility as any).nearestRoad
                            ? <>Near: {(facility as any).nearestRoad}</>
                            : (facility as any).locationLabel}
                      </p>
                    )}
                    <p className="text-xs text-gray-400">
                      {facility.location[1].toFixed(4)}, {facility.location[0].toFixed(4)}
                    </p>
                    <div className="suggestion-scores">
                      <span className="suggestion-score">
                        <span className="suggestion-score-label">Coverage: </span>
                        <span className="suggestion-score-value">
                          {(facility.coverageScore * 100).toFixed(0)}%
                        </span>
                      </span>
                      <span className="suggestion-score">
                        <span className="suggestion-score-label">Equity: </span>
                        <span className="suggestion-score-value">
                          {(facility.equityScore * 100).toFixed(0)}%
                        </span>
                      </span>
                    </div>
                  </div>
                  <Checkbox
                    id={`accept-${facility.id}`}
                    checked={facility.accepted}
                    onChange={(checked) => updateSuggestedFacility(facility.id, checked)}
                    label="Accept"
                  />
                </div>
              ))}
            </div>
          </div>
        )}
      </div>

      <div className="siting-map-container">
        <MinnesotaMap
          selectedCity={location.city}
          showTwinCitiesOverlay={true}
          className="w-full h-full"
        />
        
        {isMetro && (
          <div className="absolute top-4 left-4 bg-white rounded-lg shadow-md p-3 text-sm max-w-xs">
            <p className="text-gray-600">
              <strong>Twin Cities Metro</strong>
              <br />
              Transit data is available for this region.
            </p>
          </div>
        )}
      </div>
    </div>
  );
}

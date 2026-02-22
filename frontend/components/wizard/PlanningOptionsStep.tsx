'use client';

import React, { useState } from 'react';
import { useWizard } from '@/lib/wizardContext';
import { Checkbox } from '@/components/ui/Checkbox';
import { Slider } from '@/components/ui/Slider';
import { Banner } from '@/components/ui/Banner';

export function PlanningOptionsStep() {
  const { state, setPlanningOptions } = useWizard();
  const { planningOptions, location } = state;
  const [csvUploadError, setCsvUploadError] = useState('');

  const handleSuggestSitesChange = (checked: boolean) => {
    setPlanningOptions({
      ...planningOptions,
      suggestSites: checked,
    });

    if (checked) {
      setCsvUploadError('');
    }
  };

  const handleTimeHorizonChange = (days: number) => {
    setPlanningOptions({
      ...planningOptions,
      timeHorizonDays: days,
    });
  };

  const handleScenarioLabelChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    setPlanningOptions({
      ...planningOptions,
      scenarioLabel: e.target.value,
    });
  };

  const handleExistingFacilitiesCsvChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0] || null;

    if (!file) {
      setPlanningOptions({
        ...planningOptions,
        existingFacilitiesCsvFileName: '',
      });
      setCsvUploadError('');
      return;
    }

    const fileName = file.name.toLowerCase();
    const isCsv = fileName.endsWith('.csv');

    if (!isCsv) {
      setPlanningOptions({
        ...planningOptions,
        existingFacilitiesCsvFileName: '',
      });
      setCsvUploadError('Please upload a file in .csv format.');
      e.target.value = '';
      return;
    }

    setPlanningOptions({
      ...planningOptions,
      existingFacilitiesCsvFileName: file.name,
    });
    setCsvUploadError('');
  };

  return (
    <div className="planning-options-step">
      <h2 className="text-xl font-semibold mb-4">What do you want to plan?</h2>
      
      <div className="options-group">
        <div className={`option-item ${planningOptions.suggestSites ? 'checked' : ''}`}>
          <div className="option-item-header">
            <Checkbox
              id="suggest-sites"
              checked={planningOptions.suggestSites}
              onChange={handleSuggestSitesChange}
              label="Suggest warehouse and food bank locations"
            />
          </div>
          <p className="option-item-description">
            When checked, the flow includes a siting step using location optimization 
            for {location.city?.name || 'the selected city'}. When unchecked, the system 
            uses existing facilities only and goes directly to demand and routing simulation.
          </p>
        </div>

        {!planningOptions.suggestSites && (
          <div className="config-section">
            <h3>Existing Facilities Upload (Required)</h3>
            <p>
              Upload a CSV file of existing warehouse and food bank locations to continue.
            </p>

            <div className="mt-4">
              <label className="select-label" htmlFor="existing-facilities-csv">
                Facilities CSV (.csv only)
              </label>
              <input
                id="existing-facilities-csv"
                type="file"
                accept=".csv,text/csv"
                onChange={handleExistingFacilitiesCsvChange}
                className="file-upload-input"
              />
            </div>

            {planningOptions.existingFacilitiesCsvFileName ? (
              <p className="upload-file-name">
                Selected file: <strong>{planningOptions.existingFacilitiesCsvFileName}</strong>
              </p>
            ) : (
              <p className="upload-file-required">
                A CSV upload is required when site suggestion is unchecked.
              </p>
            )}

            {csvUploadError && (
              <Banner variant="warning" className="mt-4">
                <strong>Invalid upload:</strong> {csvUploadError}
              </Banner>
            )}
          </div>
        )}

        <div className="config-section">
          <h3>Time Horizon</h3>
          <p>
            Select the simulation time period. The default is 365 days (1 year) 
            from the chosen start date.
          </p>
          
          <Slider
            label="Simulation Days"
            value={planningOptions.timeHorizonDays}
            min={30}
            max={730}
            step={30}
            onChange={handleTimeHorizonChange}
            valueFormatter={(v) => `${v} days`}
          />
          
          <div className="mt-4">
            <label className="select-label">Start Date</label>
            <input
              type="date"
              value={planningOptions.startDate}
              onChange={(e) => setPlanningOptions({
                ...planningOptions,
                startDate: e.target.value,
              })}
              className="select-input"
            />
          </div>
        </div>

        <div className="config-section">
          <h3>Scenario Label (Optional)</h3>
          <p>Give your scenario a name for easy reference later.</p>
          
          <input
            type="text"
            placeholder="e.g., Q1 2024 Expansion Scenario"
            value={planningOptions.scenarioLabel}
            onChange={handleScenarioLabelChange}
            className="select-input"
          />
        </div>
      </div>

      <Banner variant="info" className="mt-6">
        <strong>Next Steps:</strong>{' '}
        {planningOptions.suggestSites
          ? 'You will configure facility siting preferences and run the location optimizer.'
          : 'You will upload existing facilities as a .csv file, then proceed directly to demand and routing simulation.'}
      </Banner>
    </div>
  );
}

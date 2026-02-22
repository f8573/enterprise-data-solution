'use client';

import React from 'react';
import { useWizard } from '@/lib/wizardContext';
import { Button } from '@/components/ui/Button';
import { LocationStep } from './LocationStep';
import { PlanningOptionsStep } from './PlanningOptionsStep';
import { SiteSuggestionStep } from './SiteSuggestionStep';
import { SimulationSetupStep } from './SimulationSetupStep';
import { SimulationRunningStep } from './SimulationRunningStep';
import { ResultsPage } from './ResultsPage';
import { WizardStep } from '@/types';

const STEP_CONFIG: Record<WizardStep, { title: string; stepNumber: number }> = {
  location: { title: 'Choose your focus area', stepNumber: 1 },
  planning_options: { title: 'What do you want to plan?', stepNumber: 2 },
  site_suggestion: { title: 'Suggested locations for warehouses and food banks', stepNumber: 3 },
  simulation_setup: { title: 'Simulate demand and routing over 12 months', stepNumber: 3 },
  simulation_running: { title: 'Running simulation...', stepNumber: 4 },
  results: { title: 'Scenario results – 12-month outlook', stepNumber: 4 },
};

const VISIBLE_STEPS = [
  { id: 'location', label: '1' },
  { id: 'planning_options', label: '2' },
  { id: 'site_suggestion', label: '3A' },
  { id: 'simulation_setup', label: '3B' },
  { id: 'simulation_running', label: '4' },
  { id: 'results', label: '5' },
];

export function WizardContainer() {
  const { state, canGoNext, canGoBack, nextStep, prevStep } = useWizard();
  const { currentStep } = state;

  const renderStep = () => {
    switch (currentStep) {
      case 'location':
        return <LocationStep />;
      case 'planning_options':
        return <PlanningOptionsStep />;
      case 'site_suggestion':
        return <SiteSuggestionStep />;
      case 'simulation_setup':
        return <SimulationSetupStep />;
      case 'simulation_running':
        return <SimulationRunningStep />;
      case 'results':
        return <ResultsPage />;
      default:
        return <LocationStep />;
    }
  };

  const getStepStatus = (stepId: string): 'active' | 'completed' | 'pending' => {
    const currentIndex = VISIBLE_STEPS.findIndex(s => s.id === currentStep);
    const stepIndex = VISIBLE_STEPS.findIndex(s => s.id === stepId);
    
    if (stepId === currentStep) return 'active';
    if (stepIndex < currentIndex) return 'completed';
    return 'pending';
  };

  const isResultsPage = currentStep === 'results';

  return (
    <div className="wizard-container">
      {!isResultsPage && (
        <div className="wizard-header">
          <h1>{STEP_CONFIG[currentStep].title}</h1>
          
          <div className="wizard-progress">
            {VISIBLE_STEPS.map((step, index) => {
              const status = getStepStatus(step.id);
              const isVisible = 
                step.id !== 'site_suggestion' || state.planningOptions.suggestSites || currentStep === 'site_suggestion';
              
              if (!isVisible) return null;
              
              return (
                <React.Fragment key={step.id}>
                  <div className={`wizard-step-dot ${status}`}>
                    {status === 'completed' ? '✓' : step.label}
                  </div>
                  {index < VISIBLE_STEPS.length - 1 && (
                    <div className={`wizard-step-line ${status === 'completed' ? 'completed' : ''}`} />
                  )}
                </React.Fragment>
              );
            })}
          </div>
        </div>
      )}

      <div className="wizard-content">
        {renderStep()}
      </div>

      {!isResultsPage && currentStep !== 'simulation_running' && (
        <div className="wizard-footer">
          <Button
            variant="outline"
            onClick={prevStep}
            disabled={!canGoBack}
          >
            Back
          </Button>
          <Button
            variant="primary"
            onClick={nextStep}
            disabled={!canGoNext}
          >
            {currentStep === 'simulation_setup' ? 'Run 365-day simulation' : 'Next'}
          </Button>
        </div>
      )}
    </div>
  );
}

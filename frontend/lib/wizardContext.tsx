'use client';

import React, { createContext, useContext, useState, useCallback } from 'react';
import {
  WizardState,
  WizardStep,
  LocationSelection,
  PlanningOptions,
  SitingConfiguration,
  SuggestedFacility,
  SimulationSetup,
  SimulationRun,
  SimulationResults,
  City,
  Facility,
} from '@/types';

interface WizardContextType {
  state: WizardState;
  goToStep: (step: WizardStep) => void;
  setLocation: (location: LocationSelection) => void;
  setPlanningOptions: (options: PlanningOptions) => void;
  setSitingConfig: (config: SitingConfiguration) => void;
  setSuggestedFacilities: (facilities: SuggestedFacility[]) => void;
  updateSuggestedFacility: (id: string, accepted: boolean) => void;
  setSimulationSetup: (setup: SimulationSetup) => void;
  setSimulationRun: (run: SimulationRun | null) => void;
  setSimulationResults: (results: SimulationResults | null) => void;
  resetWizard: () => void;
  canGoNext: boolean;
  canGoBack: boolean;
  nextStep: () => void;
  prevStep: () => void;
  getAcceptedFacilities: () => Facility[];
}

const initialState: WizardState = {
  currentStep: 'location',
  location: {
    city: null,
  },
  planningOptions: {
    suggestSites: false,
    timeHorizonDays: 365,
    startDate: new Date().toISOString().split('T')[0],
    scenarioLabel: '',
    existingFacilitiesCsvFileName: '',
  },
  sitingConfig: {
    facilityTypes: ['food_bank'],
    maxNewSites: 3,
    budgetLevel: 'medium',
    prioritizeHighNeed: true,
    prioritizeTransitAccess: false,
    includeRuralIsolated: true,
  },
  suggestedFacilities: [],
  simulationSetup: {
    demandIntensity: 'typical',
    coverageFocus: 'include_isolated',
    modeMix: {
      drive: 60,
      transit: 20,
      walk: 5,
      delivery: 15,
    },
  },
  simulationRun: null,
  simulationResults: null,
};

const WizardContext = createContext<WizardContextType | undefined>(undefined);

export function WizardProvider({ children }: { children: React.ReactNode }) {
  const [state, setState] = useState<WizardState>(initialState);

  const goToStep = useCallback((step: WizardStep) => {
    setState(prev => ({ ...prev, currentStep: step }));
  }, []);

  const setLocation = useCallback((location: LocationSelection) => {
    setState(prev => ({ ...prev, location }));
  }, []);

  const setPlanningOptions = useCallback((planningOptions: PlanningOptions) => {
    setState(prev => ({ ...prev, planningOptions }));
  }, []);

  const setSitingConfig = useCallback((sitingConfig: SitingConfiguration) => {
    setState(prev => ({ ...prev, sitingConfig }));
  }, []);

  const setSuggestedFacilities = useCallback((suggestedFacilities: SuggestedFacility[]) => {
    setState(prev => ({ ...prev, suggestedFacilities }));
  }, []);

  const updateSuggestedFacility = useCallback((id: string, accepted: boolean) => {
    setState(prev => ({
      ...prev,
      suggestedFacilities: prev.suggestedFacilities.map(f =>
        f.id === id ? { ...f, accepted } : f
      ),
    }));
  }, []);

  const setSimulationSetup = useCallback((simulationSetup: SimulationSetup) => {
    setState(prev => ({ ...prev, simulationSetup }));
  }, []);

  const setSimulationRun = useCallback((simulationRun: SimulationRun | null) => {
    setState(prev => ({ ...prev, simulationRun }));
  }, []);

  const setSimulationResults = useCallback((simulationResults: SimulationResults | null) => {
    setState(prev => ({ ...prev, simulationResults }));
  }, []);

  const resetWizard = useCallback(() => {
    setState(initialState);
  }, []);

  const getAcceptedFacilities = useCallback((): Facility[] => {
    return state.suggestedFacilities
      .filter(f => f.accepted)
      .map(f => ({
        id: f.id,
        name: f.name,
        type: f.type,
        location: f.location,
        capacity: f.estimatedCapacity,
        isExisting: false,
      }));
  }, [state.suggestedFacilities]);

  const getNextStep = (): WizardStep | null => {
    switch (state.currentStep) {
      case 'location':
        return 'planning_options';
      case 'planning_options':
        return state.planningOptions.suggestSites ? 'site_suggestion' : 'simulation_setup';
      case 'site_suggestion':
        return 'simulation_setup';
      case 'simulation_setup':
        return 'simulation_running';
      case 'simulation_running':
        return state.simulationRun?.status === 'completed' ? 'results' : null;
      default:
        return null;
    }
  };

  const getPrevStep = (): WizardStep | null => {
    switch (state.currentStep) {
      case 'planning_options':
        return 'location';
      case 'site_suggestion':
        return 'planning_options';
      case 'simulation_setup':
        return state.planningOptions.suggestSites ? 'site_suggestion' : 'planning_options';
      case 'simulation_running':
        return 'simulation_setup';
      case 'results':
        return null; // No going back from results
      default:
        return null;
    }
  };

  const nextStep = () => {
    const next = getNextStep();
    if (next) goToStep(next);
  };

  const prevStep = () => {
    const prev = getPrevStep();
    if (prev) goToStep(prev);
  };

  const canGoNext = (() => {
    switch (state.currentStep) {
      case 'location':
        return !!state.location.city;
      case 'planning_options':
        return state.planningOptions.suggestSites || Boolean(state.planningOptions.existingFacilitiesCsvFileName);
      case 'site_suggestion':
        return state.suggestedFacilities.some(f => f.accepted);
      case 'simulation_setup':
        return (
          state.simulationSetup.modeMix.drive +
          state.simulationSetup.modeMix.transit +
          state.simulationSetup.modeMix.walk +
          state.simulationSetup.modeMix.delivery
        ) > 0;
      case 'simulation_running':
        return state.simulationRun?.status === 'completed';
      default:
        return false;
    }
  })();

  const canGoBack = getPrevStep() !== null;

  return (
    <WizardContext.Provider
      value={{
        state,
        goToStep,
        setLocation,
        setPlanningOptions,
        setSitingConfig,
        setSuggestedFacilities,
        updateSuggestedFacility,
        setSimulationSetup,
        setSimulationRun,
        setSimulationResults,
        resetWizard,
        canGoNext,
        canGoBack,
        nextStep,
        prevStep,
        getAcceptedFacilities,
      }}
    >
      {children}
    </WizardContext.Provider>
  );
}

export function useWizard() {
  const context = useContext(WizardContext);
  if (context === undefined) {
    throw new Error('useWizard must be used within a WizardProvider');
  }
  return context;
}

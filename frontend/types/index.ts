// Authentication types
export interface User {
  id: string;
  email: string;
  roles: string[];
}

export interface JWTPayload {
  userId: string;
  email: string;
  roles: string[];
  exp: number;
}

// Location types
export interface City {
  id: string;
  name: string;
  county: string;
  isTwinCitiesMetro: boolean;
  bounds: [number, number, number, number]; // [west, south, east, north]
  center: [number, number]; // [lng, lat]
}

export interface LocationSelection {
  city: City | null;
}

// Planning options types
export interface PlanningOptions {
  suggestSites: boolean;
  timeHorizonDays: number;
  startDate: string;
  scenarioLabel: string;
  existingFacilitiesCsvFileName: string;
}

// Facility types
export type FacilityType = 'distribution_center' | 'food_bank' | 'mobile_hub';

export interface Facility {
  id: string;
  name: string;
  type: FacilityType;
  location: [number, number]; // [lng, lat]
  capacity?: number;
  isExisting: boolean;
}

export interface SuggestedFacility extends Facility {
  coverageScore: number;
  equityScore: number;
  estimatedCapacity: number;
  accepted: boolean;
}

// Siting configuration types
export interface SitingConfiguration {
  facilityTypes: FacilityType[];
  maxNewSites: number;
  budgetLevel: 'low' | 'medium' | 'high';
  prioritizeHighNeed: boolean;
  prioritizeTransitAccess: boolean;
  includeRuralIsolated: boolean;
}

// Simulation types
export interface SimulationSetup {
  demandIntensity: 'conservative' | 'typical' | 'high';
  coverageFocus: 'nearby' | 'include_isolated';
  modeMix: {
    drive: number;
    transit: number;
    walk: number;
    delivery: number;
  };
}

export interface SimulationRun {
  id: string;
  status: 'pending' | 'running' | 'completed' | 'failed';
  progress: number;
  createdAt: string;
  completedAt?: string;
  error?: string;
}

export interface DemandMetrics {
  dailyVisits: number[];
  weeklyVisits: number[];
  localDemand: number;
  regionalDemand: number;
}

export interface RoutingMetrics {
  avgTripLength: number;
  avgTravelTime: number;
  routeCoverage: number;
  transitShare?: number;
  driveShare: number;
  deliveryShare: number;
}

export interface EquityMetrics {
  highNeedBlockGroupsServed: number;
  highNeedBlockGroupsTotal: number;
  ruralIsolatedServed: number;
  ruralIsolatedTotal: number;
}

export interface SimulationResults {
  run: SimulationRun;
  facilities: Facility[];
  demand: DemandMetrics;
  routing: RoutingMetrics;
  equity: EquityMetrics;
  demandDensityGeoJSON: any;
  routesGeoJSON: any;
}

// Wizard state
export type WizardStep = 
  | 'location'
  | 'planning_options'
  | 'site_suggestion'
  | 'simulation_setup'
  | 'simulation_running'
  | 'results';

export interface WizardState {
  currentStep: WizardStep;
  location: LocationSelection;
  planningOptions: PlanningOptions;
  sitingConfig: SitingConfiguration;
  suggestedFacilities: SuggestedFacility[];
  simulationSetup: SimulationSetup;
  simulationRun: SimulationRun | null;
  simulationResults: SimulationResults | null;
}

// API response types
export interface ApiResponse<T> {
  success: boolean;
  data?: T;
  error?: string;
}

export interface CitiesResponse {
  cities: City[];
  twinCitiesMetro: City[];
}

export interface SiteSuggestionResponse {
  suggestions: SuggestedFacility[];
  heatmapGeoJSON: any;
}

export interface SimulationStartResponse {
  runId: string;
}

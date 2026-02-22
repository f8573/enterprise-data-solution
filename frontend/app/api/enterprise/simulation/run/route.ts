import { NextRequest, NextResponse } from 'next/server';
import { ApiResponse, SimulationStartResponse, SimulationSetup } from '@/types';

// Backend API URL
const BACKEND_URL = process.env.BACKEND_URL || 'http://localhost:8000';

/**
 * POST /api/enterprise/simulation/run
 * 
 * Proxies to backend: POST /enterprise/simulation/run
 * Starts a 365-day simulation and returns a runId for polling.
 */
export async function POST(request: NextRequest): Promise<NextResponse<ApiResponse<SimulationStartResponse>>> {
  try {
    const body = await request.json();
    const { 
      cityId, 
      cityName,
      setup, 
      facilities,
      suggestSites,
      siteOptions,
      scenarioName,
    }: { 
      cityId: string; 
      cityName: string;
      setup: SimulationSetup; 
      facilities: string[];
      suggestSites: boolean;
      siteOptions: any;
      scenarioName: string;
    } = body;

    // Forward request to backend
    const authHeader = request.headers.get('authorization');
    
    // Map frontend request to backend format
    const backendBody = {
      city_name: cityName || cityId,
      start_date: new Date().toISOString().split('T')[0],
      days: setup.days || 365,
      suggest_sites: suggestSites || false,
      site_options: siteOptions,
      simulation_options: {
        demandIntensity: setup.demandIntensity,
        coverageFocus: setup.coverageFocus,
        modeMix: setup.modeMix,
      },
      scenario_name: scenarioName,
      facility_ids: facilities,
    };
    
    const backendResponse = await fetch(`${BACKEND_URL}/enterprise/simulation/run`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        ...(authHeader ? { 'Authorization': authHeader } : {}),
      },
      body: JSON.stringify(backendBody),
    });

    if (!backendResponse.ok) {
      const errorData = await backendResponse.json().catch(() => ({ error: 'Backend error' }));
      return NextResponse.json(
        { success: false, error: errorData.error || `Backend returned ${backendResponse.status}` },
        { status: backendResponse.status }
      );
    }

    const data = await backendResponse.json();
    
    // Map backend response to frontend format
    if (data.success && data.data) {
      return NextResponse.json({
        success: true,
        data: {
          runId: data.data.runId,
        },
      });
    }
    
    return NextResponse.json(data);
    
  } catch (error) {
    console.error('Error proxying simulation run request:', error);
    
    const response: ApiResponse<SimulationStartResponse> = {
      success: false,
      error: 'Failed to start simulation. Is the backend server running?',
    };

    return NextResponse.json(response, { status: 503 });
  }
}

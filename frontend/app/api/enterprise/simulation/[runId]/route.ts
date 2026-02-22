import { NextRequest, NextResponse } from 'next/server';
import { ApiResponse, SimulationResults } from '@/types';

// Backend API URL
const BACKEND_URL = process.env.BACKEND_URL || 'http://localhost:8000';

/**
 * GET /api/enterprise/simulation/{runId}
 * 
 * Proxies to backend: GET /enterprise/simulation/{runId}
 * Returns simulation status and progress, or full results if complete.
 * Supports query params: start, end, mode (comma-separated)
 */
export async function GET(
  request: NextRequest,
  { params }: { params: { runId: string } }
): Promise<NextResponse<ApiResponse<SimulationResults | { status: string; progress: number }>>> {
  const { runId } = params;
  
  try {
    // Parse query parameters
    const { searchParams } = new URL(request.url);
    const start = searchParams.get('start') || undefined;
    const end = searchParams.get('end') || undefined;
    const mode = searchParams.get('mode') || undefined;
    
    // Build backend URL with query params
    const backendUrl = new URL(`${BACKEND_URL}/enterprise/simulation/${runId}`);
    if (start) backendUrl.searchParams.set('start', start);
    if (end) backendUrl.searchParams.set('end', end);
    if (mode) backendUrl.searchParams.set('mode', mode);
    
    // Forward request to backend
    const authHeader = request.headers.get('authorization');
    
    const backendResponse = await fetch(backendUrl.toString(), {
      method: 'GET',
      headers: {
        'Content-Type': 'application/json',
        ...(authHeader ? { 'Authorization': authHeader } : {}),
      },
      cache: 'no-store',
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
      const result = data.data;
      
      // Check if this is a status-only response
      if (result.status && !result.run) {
        return NextResponse.json({
          success: true,
          data: {
            status: result.status,
            progress: result.progress,
          },
        });
      }
      
      // Full results response
      return NextResponse.json({
        success: true,
        data: {
          run: {
            id: result.run.id,
            status: result.run.status,
            progress: result.run.progress,
            createdAt: result.run.createdAt,
            completedAt: result.run.completedAt,
          },
          facilities: result.facilities || [],
          demand: {
            dailyVisits: result.demand.dailyVisits,
            weeklyVisits: result.demand.weeklyVisits,
            localDemand: result.demand.localDemand,
            regionalDemand: result.demand.regionalDemand,
          },
          routing: {
            avgTripLength: result.routing.avgTripLength,
            avgTravelTime: result.routing.avgTravelTime,
            routeCoverage: result.routing.routeCoverage,
            transitShare: result.routing.transitShare,
            driveShare: result.routing.driveShare,
            deliveryShare: result.routing.deliveryShare,
          },
          equity: {
            highNeedBlockGroupsServed: result.equity.highNeedBlockGroupsServed,
            highNeedBlockGroupsTotal: result.equity.highNeedBlockGroupsTotal,
            ruralIsolatedServed: result.equity.ruralIsolatedServed,
            ruralIsolatedTotal: result.equity.ruralIsolatedTotal,
          },
          demandDensityGeoJSON: result.demand_density_geojson,
          routesGeoJSON: result.routes_geojson,
        },
      });
    }
    
    return NextResponse.json(data);
    
  } catch (error) {
    console.error('Error proxying simulation status request:', error);
    
    const response: ApiResponse<SimulationResults> = {
      success: false,
      error: 'Failed to get simulation status. Is the backend server running?',
    };

    return NextResponse.json(response, { status: 503 });
  }
}

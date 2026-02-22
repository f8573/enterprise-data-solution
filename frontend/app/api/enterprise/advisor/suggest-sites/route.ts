import { NextRequest, NextResponse } from 'next/server';
import { ApiResponse, SiteSuggestionResponse, SitingConfiguration } from '@/types';

// Backend API URL
const BACKEND_URL = process.env.BACKEND_URL || 'http://localhost:8000';

/**
 * POST /api/enterprise/advisor/suggest-sites
 * 
 * Proxies to backend: POST /enterprise/advisor/suggest-sites
 * Runs site suggestion advisor using real socioeconomic data.
 */
export async function POST(request: NextRequest): Promise<NextResponse<ApiResponse<SiteSuggestionResponse>>> {
  try {
    const body = await request.json();
    const { cityId, cityName, config }: { cityId: string; cityName: string; config: SitingConfiguration } = body;
    
    // Forward request to backend
    const authHeader = request.headers.get('authorization');
    
    // Map frontend request to backend format
    const backendBody = {
      city_name: cityName || cityId,
      start_date: new Date().toISOString().split('T')[0],
      max_new_sites: config.maxNewSites,
      facility_types: config.facilityTypes,
      prioritize_high_need: config.prioritizeHighNeed,
      prioritize_transit_access: config.prioritizeTransitAccess,
      include_rural_isolated: config.includeRuralIsolated,
    };
    
    const backendResponse = await fetch(`${BACKEND_URL}/enterprise/advisor/suggest-sites`, {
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
          suggestions: data.data.suggestions.map((s: any) => ({
            id: s.id,
            name: s.name,
            type: s.type,
            location: s.location,
            locationLabel: s.locationLabel || null,
            nearestRoad: s.nearestRoad || null,
            nearestStop: s.nearestStop || null,
            capacity: s.capacity,
            isExisting: s.is_existing,
            coverageScore: s.coverage_score,
            equityScore: s.equity_score,
            estimatedCapacity: s.estimated_capacity,
            accepted: s.accepted,
          })),
          heatmapGeoJSON: data.data.heatmapGeoJSON,
        },
      });
    }
    
    return NextResponse.json(data);
    
  } catch (error) {
    console.error('Error proxying site suggestion request:', error);
    
    const response: ApiResponse<SiteSuggestionResponse> = {
      success: false,
      error: 'Failed to generate site suggestions. Is the backend server running?',
    };

    return NextResponse.json(response, { status: 503 });
  }
}

import { NextRequest, NextResponse } from 'next/server';
import { ApiResponse, CitiesResponse } from '@/types';

// Backend API URL
const BACKEND_URL = process.env.BACKEND_URL || 'http://localhost:8000';

/**
 * GET /api/enterprise/locations/cities
 * 
 * Proxies to backend: GET /enterprise/locations/cities
 * Returns Minnesota cities with Twin Cities metro flags.
 * Data is pulled from PostGIS database, not hardcoded.
 */
export async function GET(_request: NextRequest): Promise<NextResponse<ApiResponse<CitiesResponse>>> {
  try {
    // Forward request to backend with auth header from incoming request
    const authHeader = _request.headers.get('authorization');
    
    const backendResponse = await fetch(`${BACKEND_URL}/enterprise/locations/cities`, {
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
    return NextResponse.json(data);
    
  } catch (error) {
    console.error('Error proxying cities request:', error);
    
    // Fallback: return error response
    const response: ApiResponse<CitiesResponse> = {
      success: false,
      error: 'Failed to fetch cities from backend. Is the backend server running?',
    };

    return NextResponse.json(response, { status: 503 });
  }
}

import { NextRequest, NextResponse } from 'next/server';
import { ApiResponse } from '@/types';

// Backend API URL
const BACKEND_URL = process.env.BACKEND_URL || 'http://localhost:8000';

/**
 * POST /api/auth/login
 * 
 * Proxies to backend: POST /api/auth/login
 * Authenticates user and returns JWT token.
 */
export async function POST(request: NextRequest): Promise<NextResponse<ApiResponse<any>>> {
  try {
    const body = await request.json();
    const { email, password, experience } = body;

    // Forward request to backend
    const backendResponse = await fetch(`${BACKEND_URL}/api/auth/login`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify({ email, password, experience }),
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
          token: data.data.access_token,
          tokenType: data.data.token_type,
          user: data.data.user,
        },
      });
    }
    
    return NextResponse.json(data);
    
  } catch (error) {
    console.error('Error proxying login request:', error);
    
    const response: ApiResponse<any> = {
      success: false,
      error: 'Failed to authenticate. Is the backend server running?',
    };

    return NextResponse.json(response, { status: 503 });
  }
}

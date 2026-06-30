import { NextRequest, NextResponse } from 'next/server';
import { backendHeaders } from '@/lib/backend';

const BACKEND_URL = process.env.BACKEND_URL || 'http://localhost:8000';

export async function GET(
  request: NextRequest,
  { params }: { params: { code: string } }
) {
  try {
    const code = params.code;
    const url = `${BACKEND_URL}/factsheets/${code}/ai-enrichment/status`;
    
    const response = await fetch(url, {
      headers: backendHeaders(),
      cache: 'no-store', // Disable Next.js caching
    });

    if (!response.ok) {
      const error = await response.json().catch(() => ({ detail: 'Unknown error' }));
      return NextResponse.json(
        { error: error.detail || 'Failed to fetch AI enrichment status' },
        { status: response.status }
      );
    }

    const data = await response.json();
    return NextResponse.json(data);
  } catch (error) {
    console.error('AI enrichment status error:', error);
    return NextResponse.json(
      { error: 'Failed to fetch AI enrichment status' },
      { status: 500 }
    );
  }
}

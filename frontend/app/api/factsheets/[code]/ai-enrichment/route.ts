import { NextRequest, NextResponse } from 'next/server';
import { backendHeaders } from '@/lib/backend';

const BACKEND_URL = process.env.BACKEND_URL || 'http://localhost:8000';

export async function POST(
  request: NextRequest,
  { params }: { params: { code: string } }
) {
  try {
    const code = params.code;
    const body = await request.json();
    
    const response = await fetch(
      `${BACKEND_URL}/factsheets/${code}/ai-enrichment`,
      {
        method: 'POST',
        headers: {
          ...backendHeaders(),
          'Content-Type': 'application/json',
        },
        body: JSON.stringify(body),
        cache: 'no-store', // Disable Next.js caching
      }
    );

    if (!response.ok) {
      const error = await response.json().catch(() => ({ detail: 'Unknown error' }));
      return NextResponse.json(
        { error: error.detail || error.error || 'Failed to run AI enrichment' },
        { status: response.status }
      );
    }

    const data = await response.json();
    return NextResponse.json(data);
  } catch (error) {
    console.error('AI enrichment error:', error);
    return NextResponse.json(
      { error: 'Failed to run AI enrichment' },
      { status: 500 }
    );
  }
}

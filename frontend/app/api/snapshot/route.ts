// Redirect handler for legacy /api/snapshot endpoint
// This endpoint was renamed to /api/market/snapshot
// This file prevents 404 errors from cached/old requests

import { NextResponse } from 'next/server'

export async function GET() {
  return NextResponse.json(
    { 
      error: 'This endpoint has been moved to /api/market/snapshot',
      redirect: '/api/market/snapshot'
    },
    { status: 301 } // Permanent redirect
  )
}

export async function POST() {
  return NextResponse.json(
    { 
      error: 'This endpoint has been moved to /api/market/snapshot/update',
      redirect: '/api/market/snapshot/update'
    },
    { status: 301 } // Permanent redirect
  )
}

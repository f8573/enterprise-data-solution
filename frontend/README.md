# Northstar Access Studio

An enterprise-facing UI for planning and simulating food access interventions across Minnesota, with detailed transit and road-network operations limited to the Twin Cities 10-county metro.

## Features

- **Location Selection**: Choose from Minnesota cities with Twin Cities metro detection
- **Site Suggestion**: Optional facility siting using location optimization
- **365-Day Simulation**: Probabilistic demand and routing simulation
- **Results Visualization**: Map, charts, and equity metrics

## Tech Stack

- **Framework**: Next.js 14 (App Router)
- **Language**: TypeScript
- **Styling**: CSS (globals.css)
- **Maps**: MapLibre GL
- **State Management**: React Context

## Getting Started

### Installation

```bash
cd frontend
npm install
```

### Development

```bash
npm run dev
```

Open [http://localhost:3000](http://localhost:3000) in your browser.

### Login

Use any email/password combination. Select "Enterprise" to access Northstar Access Studio.

## Project Structure

```
frontend/
├── app/
│   ├── api/
│   │   └── enterprise/
│   │       ├── locations/cities/       # GET /api/enterprise/locations/cities
│   │       ├── advisor/suggest-sites/  # POST /api/enterprise/advisor/suggest-sites
│   │       └── simulation/             # Simulation API routes
│   ├── enterprise/                     # Main enterprise app
│   ├── login/                          # Login page
│   ├── layout.tsx                      # Root layout
│   └── page.tsx                        # Root redirect
├── components/
│   ├── ui/                             # UI components (Button, Card, etc.)
│   ├── map/                            # Map components
│   └── wizard/                         # Wizard step components
├── lib/
│   ├── auth.ts                         # Authentication utilities
│   ├── utils.ts                        # Helper functions
│   └── wizardContext.tsx               # Wizard state management
├── types/
│   └── index.ts                        # TypeScript types
└── styles/
    └── globals.css                     # Global styles
```

## User Flow

1. **Login** → Select experience (Enterprise)
2. **Step 1**: Select Minnesota city
3. **Step 2**: Choose planning options
   - Checkbox: "Suggest warehouse and food bank locations"
   - Time horizon (default 365 days)
4. **Branch A** (if checkbox checked): Facility siting configuration
5. **Branch B** (if checkbox unchecked): Skip to simulation setup
6. **Simulation**: 365-day demand and routing simulation
7. **Results**: View map, demand charts, routing efficiency, equity metrics

## API Endpoints

- `GET /api/enterprise/locations/cities` - Get Minnesota cities list
- `POST /api/enterprise/advisor/suggest-sites` - Get facility suggestions
- `POST /api/enterprise/simulation/run` - Start simulation
- `GET /api/enterprise/simulation/{runId}` - Get simulation status/results

## Location Restrictions

- **All modeling**: Minnesota only
- **Transit data**: Twin Cities 10-county metro only
- Non-metro cities use drive and delivery routing only

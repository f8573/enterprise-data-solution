import clsx, { ClassValue } from 'clsx';

export function cn(...inputs: ClassValue[]): string {
  return clsx(inputs);
}

export function formatDate(date: string | Date): string {
  const d = new Date(date);
  return d.toLocaleDateString('en-US', {
    year: 'numeric',
    month: 'short',
    day: 'numeric',
  });
}

export function formatNumber(num: number, decimals: number = 0): string {
  return num.toLocaleString('en-US', {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  });
}

export function generateId(): string {
  return `${Date.now()}-${Math.random().toString(36).substr(2, 9)}`;
}

export function sleep(ms: number): Promise<void> {
  return new Promise(resolve => setTimeout(resolve, ms));
}

// Minnesota bounds
export const MINNESOTA_BOUNDS: [number, number, number, number] = [
  -97.5,  // west
  43.5,   // south
  -89.5,  // east
  49.5,   // north
];

export const MINNESOTA_CENTER: [number, number] = [-93.5, 46.0];

// Twin Cities metro bounds (approximate)
export const TWIN_CITIES_BOUNDS: [number, number, number, number] = [
  -94.0,  // west
  44.5,   // south
  -92.5,  // east
  45.5,   // north
];

// Check if a city is in Twin Cities metro
export function isTwinCitiesMetro(cityName: string): boolean {
  const twinCitiesCities = [
    'Minneapolis',
    'Saint Paul',
    'St. Paul',
    'Bloomington',
    'Brooklyn Park',
    'Plymouth',
    'Eagan',
    'Eden Prairie',
    'Maple Grove',
    'Burnsville',
    'Blaine',
    'Lakeville',
    'Minnetonka',
    'Apple Valley',
    'Edina',
    'St. Louis Park',
    'Mankato',
    'Shakopee',
    'Roseville',
    'Coon Rapids',
    'Maplewood',
    'Inver Grove Heights',
    'Richfield',
    'Andover',
    'Cottage Grove',
    'Woodbury',
    'Oakdale',
    'Fridley',
    'Shoreview',
    'Prior Lake',
    'Rosemount',
    'Savage',
    'Chanhassen',
    'Elk River',
    'Chaska',
  ];
  
  return twinCitiesCities.some(c => 
    cityName.toLowerCase().includes(c.toLowerCase()) ||
    c.toLowerCase().includes(cityName.toLowerCase())
  );
}

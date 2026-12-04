// Public browser configuration only. Never put secrets, service_role keys, or n8n URLs here.
const CONFIG = {
  USE_MOCK: false, // set true only for offline UI demos
  API_BASE_URL: 'http://localhost:8000', // local default; set to your deployed FastAPI proxy URL (https://...)
  SUPABASE_URL: 'https://YOUR_PROJECT_REF.supabase.co', // Supabase › Project Settings › API › Project URL
  SUPABASE_ANON_KEY: 'YOUR_SUPABASE_ANON_KEY' // the PUBLIC anon key only – never the service_role key
};

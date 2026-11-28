// Public browser configuration only. Never put secrets, service_role keys, or n8n URLs here.
const CONFIG = {
  USE_MOCK: false, // set true only for offline UI demos
  API_BASE_URL: 'http://localhost:8000', // <-- replace with the deployed FastAPI proxy URL
  SUPABASE_URL: 'https://YOUR_PROJECT_REF.supabase.co' /* <-- fill */,
  SUPABASE_ANON_KEY: 'YOUR_SUPABASE_ANON_KEY' /* <-- fill (public anon key only) */
};

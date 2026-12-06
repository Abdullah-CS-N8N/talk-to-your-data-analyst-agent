// Public browser configuration only. Never put secrets, service_role keys, or n8n URLs here.
const CONFIG = {
  USE_MOCK: false, // set true only for offline UI demos
  API_BASE_URL: 'http://localhost:8001', // local default; set to your deployed FastAPI proxy URL (https://...)
  SUPABASE_URL: 'https://krruabrjxisofgyoefhn.supabase.co',
  SUPABASE_ANON_KEY: 'eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJzdXBhYmFzZSIsInJlZiI6ImtycnVhYnJqeGlzb2ZneW9lZmhuIiwicm9sZSI6ImFub24iLCJpYXQiOjE3OTU5NzE1MTMsImV4cCI6MjExMTU0NzUxM30.gQW5H4A9RffMXslMSrLTGyy9uqiP9UqrUWTP9KabU0k'
};

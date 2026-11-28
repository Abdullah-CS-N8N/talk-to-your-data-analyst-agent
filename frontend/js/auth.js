// Supabase Auth session management and login guard.
let _supa = null;

function getSupabaseClient() {
  if (_supa) return _supa;
  if (!window.supabase || !CONFIG.SUPABASE_URL || !CONFIG.SUPABASE_ANON_KEY) return null;
  _supa = window.supabase.createClient(CONFIG.SUPABASE_URL, CONFIG.SUPABASE_ANON_KEY);
  return _supa;
}

async function getToken() {
  if (CONFIG.USE_MOCK) return null;
  const client = getSupabaseClient();
  if (!client) return null;
  const { data } = await client.auth.getSession();
  return data && data.session ? data.session.access_token : null;
}

async function getUserEmail() {
  if (CONFIG.USE_MOCK) return 'mock@nexora.local';
  const client = getSupabaseClient();
  if (!client) return '';
  const { data } = await client.auth.getSession();
  return data && data.session && data.session.user ? data.session.user.email : '';
}

async function signOut() {
  if (!CONFIG.USE_MOCK) {
    const client = getSupabaseClient();
    if (client) await client.auth.signOut();
  }
  location.href = 'login.html';
}

async function requireAuth() {
  if (CONFIG.USE_MOCK) return true;
  const token = await getToken();
  if (!token) {
    location.href = 'login.html';
    return false;
  }
  return true;
}

async function initUserSidebar() {
  const emailEl = document.getElementById('email');
  const iniEl = document.getElementById('ini');
  const outBtn = document.getElementById('signout');
  const email = await getUserEmail();
  if (emailEl && email) {
    emailEl.textContent = email;
    emailEl.setAttribute('title', email);
  }
  if (iniEl && email) iniEl.textContent = email[0].toUpperCase();
  if (outBtn) outBtn.onclick = signOut;
}

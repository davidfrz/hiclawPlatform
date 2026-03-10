const API = '/api';
let token = localStorage.getItem('hiclaw_token');
let currentUsername = localStorage.getItem('hiclaw_username');

// --- Tab switching ---
function showTab(tab) {
    document.getElementById('login-form').style.display = tab === 'login' ? '' : 'none';
    document.getElementById('register-form').style.display = tab === 'register' ? '' : 'none';
    document.querySelectorAll('.tab').forEach(t => t.classList.remove('active'));
    event.target.classList.add('active');
    document.getElementById('auth-error').textContent = '';
}

// --- API helper ---
async function api(path, method, body) {
    method = method || 'GET';
    const opts = { method: method, headers: {} };
    if (token) opts.headers['Authorization'] = 'Bearer ' + token;
    if (body) {
        opts.headers['Content-Type'] = 'application/json';
        opts.body = JSON.stringify(body);
    }
    const res = await fetch(API + path, opts);
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || 'Request failed');
    return data;
}

// --- Auth ---
async function handleLogin(e) {
    e.preventDefault();
    try {
        const data = await api('/auth/login', 'POST', {
            username: document.getElementById('login-username').value,
            password: document.getElementById('login-password').value,
        });
        saveAuth(data);
        showDashboard();
    } catch (err) {
        document.getElementById('auth-error').textContent = err.message;
    }
}

async function handleRegister(e) {
    e.preventDefault();
    try {
        const data = await api('/auth/register', 'POST', {
            username: document.getElementById('reg-username').value,
            email: document.getElementById('reg-email').value || null,
            password: document.getElementById('reg-password').value,
        });
        saveAuth(data);
        showDashboard();
    } catch (err) {
        document.getElementById('auth-error').textContent = err.message;
    }
}

function saveAuth(data) {
    token = data.token;
    currentUsername = data.username;
    localStorage.setItem('hiclaw_token', token);
    localStorage.setItem('hiclaw_username', currentUsername);
}

function logout() {
    token = null;
    currentUsername = null;
    localStorage.removeItem('hiclaw_token');
    localStorage.removeItem('hiclaw_username');
    document.getElementById('auth-section').style.display = '';
    document.getElementById('dashboard-section').style.display = 'none';
}

// --- Dashboard ---
async function showDashboard() {
    document.getElementById('auth-section').style.display = 'none';
    document.getElementById('dashboard-section').style.display = '';
    document.getElementById('current-user').textContent = currentUsername;
    await refreshStatus();
}

async function refreshStatus() {
    try {
        const data = await api('/tenants/status');
        const el = document.getElementById('status-info');
        const connCard = document.getElementById('connection-card');

        if (data.status === 'not_provisioned') {
            el.innerHTML = '<span class="badge yellow">Not Provisioned</span><p class="hint">Click "Provision Agent Team" to get started</p>';
            connCard.style.display = 'none';
        } else {
            var statusClass = data.container_status === 'running' ? 'green' : 'gray';
            el.innerHTML =
                '<p>Status: <span class="badge ' + statusClass + '">' + data.container_status + '</span></p>' +
                '<p>Admin User: <code>' + data.admin_user + '</code></p>' +
                '<p>LLM: ' + (data.llm_provider || 'Not configured') + ' / ' + (data.default_model || '-') + '</p>';

            // Show connection info
            connCard.style.display = '';
            var host = window.location.hostname;
            var elementUrl = 'http://' + host + ':' + data.port_element;
            var gatewayUrl = 'http://' + host + ':' + data.port_gateway;
            document.getElementById('info-matrix-server').textContent = gatewayUrl;
            document.getElementById('info-matrix-user').textContent = data.admin_user;
            document.getElementById('info-matrix-pass').textContent = data.admin_password;
            document.getElementById('info-element-link').href = elementUrl;
            document.getElementById('info-element-link').textContent = 'Open Element Web';
        }
    } catch (err) {
        if (err.message.includes('Invalid token')) {
            logout();
            return;
        }
        document.getElementById('status-info').textContent = 'Error: ' + err.message;
    }
}

async function provisionTenant() {
    try {
        showMessage('Provisioning agent team...');
        await api('/tenants/provision', 'POST');
        showMessage('Agent team provisioned! Now configure your LLM API key.');
        await refreshStatus();
    } catch (err) { showMessage(err.message, true); }
}

async function reprovisionTenant() {
    if (!confirm('This will stop your agent team, reset all Matrix credentials, and clear chat history. Continue?')) return;
    try {
        showMessage('Re-provisioning agent team (resetting credentials)...');
        await api('/tenants/reprovision', 'POST');
        showMessage('Agent team re-provisioned with fresh credentials. Configure LLM and start again.');
        await refreshStatus();
    } catch (err) { showMessage(err.message, true); }
}

async function saveLLM(e) {
    e.preventDefault();
    try {
        await api('/tenants/llm', 'POST', {
            llm_provider: document.getElementById('llm-provider').value,
            llm_api_key: document.getElementById('llm-api-key').value,
            llm_base_url: document.getElementById('llm-base-url').value,
            default_model: document.getElementById('llm-model').value,
        });
        showMessage('LLM configuration saved!');
        document.getElementById('llm-api-key').value = '';
        await refreshStatus();
    } catch (err) { showMessage(err.message, true); }
}

async function startTenant() {
    try {
        showMessage('Starting agent team... This may take up to 60 seconds.');
        await api('/tenants/start', 'POST');
        showMessage('Agent team started! Open Element Web to chat with your agents.');
        await refreshStatus();
    } catch (err) { showMessage(err.message, true); }
}

async function stopTenant() {
    if (!confirm('Stop your agent team? Workers will also be stopped.')) return;
    try {
        await api('/tenants/stop', 'POST');
        showMessage('Agent team stopped.');
        await refreshStatus();
    } catch (err) { showMessage(err.message, true); }
}

function showMessage(msg, isError) {
    const el = document.getElementById('dashboard-message');
    el.textContent = msg;
    el.className = isError ? 'message error' : 'message success';
    if (!isError) {
        setTimeout(function() { el.textContent = ''; el.className = 'message'; }, 8000);
    }
}

// --- Init ---
if (token) {
    showDashboard();
}

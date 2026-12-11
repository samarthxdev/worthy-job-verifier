/* ==========================================================================
   worthy. — Rebuilt Frontend Application Logic
   ========================================================================== */

let currentPassportId = null;
let currentInputMode = 'text';
let currentUser = null;
let savedResume = null;
let authMode = 'login';
let csrfToken = (document.querySelector('meta[name="csrf-token"]') || {}).content || '';

function escapeHtml(value) {
    if (value === null || value === undefined) return '';
    return String(value)
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;')
        .replace(/'/g, '&#39;');
}

function safeHttpUrl(url) {
    try {
        const parsed = new URL(String(url || '').trim(), window.location.origin);
        if (parsed.protocol === 'https:' || parsed.protocol === 'http:') {
            return parsed.href;
        }
    } catch (e) {}
    return '#';
}

async function fetchJsonSafe(url, options) {
    const resp = await fetch(url, options);
    const contentType = resp.headers.get('content-type') || '';
    if (!contentType.includes('application/json')) {
        throw new Error(`Server returned HTTP ${resp.status}`);
    }
    const data = await resp.json();
    return { ok: resp.ok, status: resp.status, data };
}

function openServiceView(viewName, subTab) {
    const homeEl = document.getElementById('view-home');
    if (homeEl) homeEl.classList.toggle('hidden', viewName !== 'home');

    document.querySelectorAll('.service-view').forEach(el => {
        el.classList.toggle('hidden', el.id !== `view-${viewName}`);
    });

    if (viewName === 'ats' && subTab) {
        switchAtsTab(subTab);
    }
    if (viewName === 'history') {
        const guestPrompt = document.getElementById('history-guest-prompt');
        const histSec = document.getElementById('user-history-section');
        if (currentUser) {
            if (guestPrompt) guestPrompt.classList.add('hidden');
            if (histSec) histSec.classList.remove('hidden');
            loadUserHistory();
        } else {
            if (guestPrompt) guestPrompt.classList.remove('hidden');
            if (histSec) histSec.classList.add('hidden');
        }
    }
    if (viewName === 'roadmaps') {
        loadRoadmap(activeRoadmapSlug || 'backend-python');
    }

    window.scrollTo({ top: 0, behavior: 'smooth' });
}

function scrollToInput() {
    openServiceView('verify');
    const card = document.getElementById('check-job-card');
    if (card) card.scrollIntoView({ behavior: 'smooth' });
}

function updateFileLabel(input, targetId) {
    const label = document.getElementById(targetId);
    if (label && input.files && input.files[0]) {
        label.innerText = `Selected file: ${input.files[0].name}`;
    }
}

function toggleAccordion(id) {
    const box = document.getElementById(id);
    if (box) box.classList.toggle('hidden');
}

function switchInputMode(mode) {
    currentInputMode = mode;
    ['text', 'url', 'doc', 'img'].forEach(m => {
        const btn = document.getElementById(`input-mode-${m}-btn`);
        const container = document.getElementById(`mode-input-${m}-container`);
        if (btn) btn.classList.remove('active');
        if (container) container.classList.add('hidden');
    });

    const activeBtn = document.getElementById(`input-mode-${mode}-btn`);
    const activeContainer = document.getElementById(`mode-input-${mode}-container`);
    if (activeBtn) activeBtn.classList.add('active');
    if (activeContainer) activeContainer.classList.remove('hidden');
}

// Unified Job Decision Handler
async function handleDecisionSubmit(e) {
    e.preventDefault();
    const candEl = document.getElementById('decision-cand-text');
    const candText = candEl ? candEl.value.trim() : '';
    const submitBtn = document.getElementById('main-check-btn');
    const loadingState = document.getElementById('worthy-loading-state');
    const resultPanel = document.getElementById('decision-result-panel');

    if (candText.length < 30) {
        alert('Please upload your PDF resume (.pdf) before verifying a job.');
        document.getElementById('cand-pdf-dropzone')?.scrollIntoView({ behavior: 'smooth', block: 'center' });
        return;
    }

    submitBtn.innerHTML = '<i class="fa-solid fa-spinner fa-spin"></i> Checking your job...';
    submitBtn.disabled = true;

    if (loadingState) loadingState.classList.remove('hidden');
    if (resultPanel) resultPanel.classList.add('hidden');

    try {
        let ingestRes = null;

        if (currentInputMode === 'text') {
            const jobText = document.getElementById('decision-job-text').value.trim();
            if (!jobText) {
                alert('Please paste a job description text.');
                resetBtnState(submitBtn, loadingState);
                return;
            }
            const resp = await fetch('/ingest_universal_job', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ text: jobText })
            });
            ingestRes = await resp.json();

        } else if (currentInputMode === 'url') {
            const jobUrl = document.getElementById('decision-job-url').value.trim();
            if (!jobUrl) {
                alert('Please enter a valid job URL link.');
                resetBtnState(submitBtn, loadingState);
                return;
            }
            const resp = await fetch('/ingest_universal_job', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ url: jobUrl })
            });
            ingestRes = await resp.json();

        } else if (currentInputMode === 'doc') {
            const docInput = document.getElementById('decision-job-doc');
            if (!docInput.files || docInput.files.length === 0) {
                alert('Please select a PDF, DOCX, or TXT file.');
                resetBtnState(submitBtn, loadingState);
                return;
            }
            const formData = new FormData();
            formData.append('file', docInput.files[0]);
            const resp = await fetch('/ingest_universal_job', {
                method: 'POST',
                body: formData
            });
            ingestRes = await resp.json();

        } else if (currentInputMode === 'img') {
            const imgInput = document.getElementById('decision-job-img');
            if (!imgInput.files || imgInput.files.length === 0) {
                alert('Please select a screenshot or image file.');
                resetBtnState(submitBtn, loadingState);
                return;
            }
            const formData = new FormData();
            formData.append('file', imgInput.files[0]);
            const resp = await fetch('/ingest_universal_job', {
                method: 'POST',
                body: formData
            });
            ingestRes = await resp.json();
        }

        if (!ingestRes || !ingestRes.success) {
            alert('Could not read this job: ' + (ingestRes ? (ingestRes.error?.message || ingestRes.error) : 'Unknown error'));
            resetBtnState(submitBtn, loadingState);
            return;
        }

        const extFields = ingestRes.extracted_fields;

        // Candidate Profile Evaluation (Required)
        const { ok: candOk, data: candRes } = await fetchJsonSafe('/upload_resume', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ text: candText })
        });
        if (!candOk || !candRes || !candRes.success || !candRes.candidate_profile) {
            alert('Please provide a valid resume: ' + (candRes?.error?.message || candRes?.error || 'Could not parse resume.'));
            resetBtnState(submitBtn, loadingState);
            return;
        }
        const candProfile = candRes.candidate_profile;
        const resumeStatus = candRes.extraction_status;

        // Decision Engine Call
        const evalResp = await fetch('/evaluate_should_i_apply', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                job_data: extFields,
                candidate_profile: candProfile,
                job_fields_status: ingestRes.fields_status,
                resume_extraction_status: resumeStatus
            })
        });
        const evalRes = await evalResp.json();

        if (loadingState) loadingState.classList.add('hidden');

        if (evalRes.success) {
            if (resultPanel) resultPanel.classList.remove('hidden');

            const fullDrawer = document.getElementById('full-analysis-drawer');
            if (fullDrawer) fullDrawer.classList.add('hidden');

            const passport = evalRes.job_passport;
            const report = evalRes.decision_report || {};
            const actionData = passport.what_would_change_our_decision || evalRes.actionable_decisions;

            currentPassportId = passport.metadata ? passport.metadata.passport_id : 'PASSPORT-1001';

            // Job Identity Header
            document.getElementById('pass-job-title').innerText = passport.job_identity ? passport.job_identity.job_title : (extFields.job_title || 'Software Engineer');
            document.getElementById('pass-company-location').innerText = passport.job_identity ? `${passport.job_identity.company_name} | ${passport.job_identity.location}` : `${extFields.company_name || 'Company'} | Remote`;

            // Verdict Banner
            const verdictBanner = document.getElementById('decision-verdict-banner');
            const verdictIcon = document.getElementById('decision-verdict-icon');
            const verdictText = document.getElementById('decision-verdict-text');
            const verdictSub = document.getElementById('verdict-subtitle-text');

            const verdictStr = report.verdict || '';
            if (verdictStr.includes('WORTH APPLYING') || verdictStr === 'APPLY') {
                verdictBanner.className = 'verdict-banner-worthy verdict-apply';
                verdictIcon.className = 'fa-solid fa-circle-check';
                verdictText.innerText = '🟢 WORTH APPLYING';
                verdictSub.innerText = 'High safety, strong candidate fit, and fair compensation.';
            } else if (verdictStr.includes('CAUTION') || verdictStr.includes('CHECK') || verdictStr === 'CHECK_FIRST') {
                verdictBanner.className = 'verdict-banner-worthy verdict-check';
                verdictIcon.className = 'fa-solid fa-circle-exclamation';
                verdictText.innerText = '🟡 CHECK FIRST';
                verdictSub.innerText = 'Some details or compensation require verification before applying.';
            } else {
                verdictBanner.className = 'verdict-banner-worthy verdict-avoid';
                verdictIcon.className = 'fa-solid fa-triangle-exclamation';
                verdictText.innerText = '🔴 NOT WORTH THE RISK';
                verdictSub.innerText = 'Significant safety concerns or fee requests detected.';
            }

            // Three Core Dimensions
            const trustScore = passport.trust ? passport.trust.safety_score : 90;
            const fitScore = passport.candidate_fit ? passport.candidate_fit.candidate_match_score : 85;
            const salObj = passport.salary || {};
            const salaryRange = salObj.salary_disclosed
                ? (salObj.advertised_salary || salObj.expected_range || 'Not Disclosed')
                : (salObj.expected_range || salObj.estimated_salary || 'Estimated by Model');
            const salaryPosition = salObj.salary_disclosed
                ? (salObj.position_label || 'Disclosed Salary')
                : 'Estimated (Salary not disclosed)';

            document.getElementById('dim-trust').innerText = trustScore;
            document.getElementById('dim-fit').innerText = (typeof fitScore === 'number') ? `${fitScore}%` : 'No Resume';
            document.getElementById('dim-salary').innerText = salaryRange;
            document.getElementById('salary-position-badge').innerText = salaryPosition;

            // Populate Short Why Summary List
            const whyList = document.getElementById('short-why-list');
            if (whyList) {
                let whyItems = [];
                if (passport.evidence && passport.evidence.all_evidence && passport.evidence.all_evidence.length > 0) {
                    whyItems = passport.evidence.all_evidence.slice(0, 3).map(e => e.description || e.title);
                } else if (passport.warnings && passport.warnings.length > 0) {
                    whyItems = passport.warnings.slice(0, 3).map(w => w.description || w.title);
                } else {
                    whyItems = [
                        'Company information checks out.',
                        'Candidate profile matches required skills.',
                        'Advertised compensation falls within market expected range.'
                    ];
                }
                whyList.innerHTML = whyItems.map(item => `<li>${escapeHtml(item)}</li>`).join('');
            }

            // Actions & Guidance
            if (actionData && actionData.primary_action) {
                document.getElementById('action-engine-primary-text').innerText = actionData.primary_action.recommended_action || actionData.primary_action;
            } else if (actionData && actionData.summary_statement) {
                document.getElementById('action-engine-primary-text').innerText = actionData.summary_statement;
            }

            if (actionData && actionData.actionable_steps) {
                const list = document.getElementById('actions-list-container');
                list.innerHTML = actionData.actionable_steps.map(s => `<li>${escapeHtml(s.action || s)}</li>`).join('');
            } else if (actionData && actionData.actions) {
                const list = document.getElementById('actions-list-container');
                list.innerHTML = actionData.actions.map(a => `<li>${escapeHtml(a.action_text || a.title || a)}</li>`).join('');
            }

            // Evidence Details
            if (passport.evidence && passport.evidence.all_evidence) {
                const evList = document.getElementById('evidence-list-container');
                evList.innerHTML = passport.evidence.all_evidence.map(e => `<p style="font-size:0.9rem; margin-bottom:4px;"><strong>${escapeHtml(e.title)}:</strong> ${escapeHtml(e.description)}</p>`).join('');
            }

            // Passport Meta
            lastPassportId = passport.metadata ? passport.metadata.passport_id : null;
            document.getElementById('pass-id').innerText = lastPassportId || 'PASSPORT-1001';
            document.getElementById('pass-date').innerText = passport.metadata ? passport.metadata.analyzed_date : '26 Aug 2026';
            const fbStatus = document.getElementById('adaptive-feedback-status');
            if (fbStatus) fbStatus.classList.add('hidden');
            const fbLpa = document.getElementById('adaptive-actual-lpa');
            if (fbLpa) fbLpa.value = '';

            resultPanel.scrollIntoView({ behavior: 'smooth' });
            if (currentUser) loadUserHistory();
        } else {
            alert('Failed to evaluate decision: ' + (evalRes.error?.message || evalRes.error));
        }
    } catch (err) {
        if (loadingState) loadingState.classList.add('hidden');
        alert('Server Connection Error. Make sure app.py is active.');
    } finally {
        resetBtnState(submitBtn, loadingState);
    }
}

let lastPassportId = null;

async function submitAdaptiveFeedback(isAccurate, isScamOverride) {
    if (!lastPassportId) return alert('Verify a job first before submitting feedback.');
    const lpaVal = document.getElementById('adaptive-actual-lpa')?.value;
    const payload = {
        passport_id: lastPassportId,
        useful: isAccurate,
        helpfulness_rating: isAccurate ? 5 : 2,
    };
    if (typeof isScamOverride === 'boolean') {
        payload.is_scam_label = isScamOverride;
    }
    if (lpaVal && !Number.isNaN(Number(lpaVal))) {
        payload.actual_salary_lpa = Number(lpaVal);
    }
    try {
        const { ok, data } = await fetchJsonSafe('/record_feedback', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                'X-CSRF-Token': csrfToken
            },
            body: JSON.stringify(payload)
        });
        const statusEl = document.getElementById('adaptive-feedback-status');
        if (ok && data && !data.error) {
            if (statusEl) {
                statusEl.innerText = data.learning_updated ? '✓ Learned & saved' : '✓ Feedback saved';
                statusEl.classList.remove('hidden');
            }
        } else {
            alert(data?.error?.message || 'Could not save feedback.');
        }
    } catch (err) {
        alert('Error saving feedback: ' + err.message);
    }
}

function resetBtnState(btn, loading) {
    if (btn) {
        btn.innerHTML = 'Check this job →';
        btn.disabled = false;
    }
    if (loading) loading.classList.add('hidden');
}

// ==========================================================================
// Authentication & Persistent Resume Profile
// ==========================================================================

function continueAsGuestWithGate() {
    closeAuthModal();
}

function openAuthModal(mode = 'login') {
    switchAuthTab(mode);
    const modal = document.getElementById('auth-gate-overlay');
    const err = document.getElementById('auth-error-msg');
    if (err) err.classList.add('hidden');
    if (modal) modal.classList.remove('hidden');
}

function closeAuthModal() {
    const modal = document.getElementById('auth-gate-overlay');
    if (modal) modal.classList.add('hidden');
}

function switchAuthTab(mode) {
    authMode = mode;
    const isReg = mode === 'register';
    const nameGroup = document.getElementById('auth-name-group');
    const title = document.getElementById('auth-modal-title');
    const btn = document.getElementById('auth-submit-btn');
    const tabLogin = document.getElementById('auth-tab-login');
    const tabReg = document.getElementById('auth-tab-register');

    if (nameGroup) nameGroup.classList.toggle('hidden', !isReg);
    if (title) title.innerText = isReg ? 'Create your Worthy ID' : 'Sign in with Worthy ID';
    if (btn) btn.innerText = isReg ? 'Create Account' : 'Sign In';
    if (tabLogin) tabLogin.classList.toggle('active', !isReg);
    if (tabReg) tabReg.classList.toggle('active', isReg);
}

async function handleAuthSubmit(e) {
    e.preventDefault();
    const name = (document.getElementById('auth-name')?.value || '').trim();
    const email = (document.getElementById('auth-email')?.value || '').trim();
    const password = document.getElementById('auth-password')?.value || '';
    const errBox = document.getElementById('auth-error-msg');
    if (errBox) errBox.classList.add('hidden');

    const endpoint = authMode === 'register' ? '/api/auth/register' : '/api/auth/login';
    const payload = authMode === 'register' ? { name, email, password } : { email, password };

    try {
        const { ok, data } = await fetchJsonSafe(endpoint, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload)
        });
        if (!ok || !data.success) {
            const msg = data?.error?.message || 'Authentication failed.';
            if (errBox) {
                errBox.innerText = msg;
                errBox.classList.remove('hidden');
            }
            return;
        }
        if (data.csrf_token) csrfToken = data.csrf_token;
        applyAuthState(data.user, data.active_resume || null);
        closeAuthModal();
    } catch (err) {
        if (errBox) {
            errBox.innerText = 'Unable to connect to server.';
            errBox.classList.remove('hidden');
        }
    }
}

async function handleLogout() {
    try {
        await fetchJsonSafe('/api/auth/logout', {
            method: 'POST',
            headers: { 'X-CSRF-Token': csrfToken }
        });
    } catch (e) {}
    applyAuthState(null, null);
    openAuthModal('login');
}

function applyAuthState(user, activeResume) {
    currentUser = user;
    savedResume = activeResume;

    const guestCtrl = document.getElementById('auth-guest-controls');
    const userCtrl = document.getElementById('auth-user-controls');
    const badge = document.getElementById('auth-user-badge');
    const saveBtn = document.getElementById('save-resume-btn');
    const uploadBtn = document.getElementById('upload-save-resume-btn');
    const savedStatus = document.getElementById('saved-resume-status');
    const persistHint = document.getElementById('resume-persist-hint');
    const historySec = document.getElementById('user-history-section');
    const candInput = document.getElementById('decision-cand-text');

    if (user) {
        if (guestCtrl) guestCtrl.classList.add('hidden');
        if (userCtrl) userCtrl.classList.remove('hidden');
        if (badge) badge.innerText = `Hi, ${user.name}`;
        if (saveBtn) saveBtn.classList.remove('hidden');
        if (uploadBtn) uploadBtn.classList.remove('hidden');
        if (persistHint) persistHint.classList.add('hidden');
        if (historySec) historySec.classList.remove('hidden');

        if (activeResume && activeResume.raw_text) {
            if (candInput) candInput.value = activeResume.raw_text;
            const pdfNameEl = document.getElementById('cand-pdf-file-name');
            if (pdfNameEl) pdfNameEl.innerText = `✓ Loaded: ${activeResume.title || 'Saved Resume.pdf'}`;
            if (savedStatus) savedStatus.classList.remove('hidden');
        } else {
            if (savedStatus) savedStatus.classList.add('hidden');
        }
        loadUserHistory();
    } else {
        if (guestCtrl) guestCtrl.classList.remove('hidden');
        if (userCtrl) userCtrl.classList.add('hidden');
        if (saveBtn) saveBtn.classList.add('hidden');
        if (uploadBtn) uploadBtn.classList.add('hidden');
        if (savedStatus) savedStatus.classList.add('hidden');
        if (persistHint) persistHint.classList.remove('hidden');
        if (historySec) historySec.classList.add('hidden');
    }
}

async function loadAuthState() {
    try {
        const { ok, data } = await fetchJsonSafe('/api/auth/me', { method: 'GET' });
        if (ok && data) {
            if (data.csrf_token) csrfToken = data.csrf_token;
            applyAuthState(data.authenticated ? data.user : null, data.active_resume || null);
        }
    } catch (e) {}
}

async function handleSaveResumeText() {
    const text = (document.getElementById('decision-cand-text')?.value || '').trim();
    if (text.length < 30) {
        return alert('Please enter at least 30 characters of resume text before saving.');
    }
    try {
        const { ok, data } = await fetchJsonSafe('/api/profile/resume', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                'X-CSRF-Token': csrfToken
            },
            body: JSON.stringify({ text })
        });
        if (ok && data.success && data.resume) {
            savedResume = data.resume;
            const savedStatus = document.getElementById('saved-resume-status');
            if (savedStatus) savedStatus.classList.remove('hidden');
            alert('Resume saved to your profile! You will not need to re-paste it next time.');
        } else {
            alert(data?.error?.message || 'Could not save resume.');
        }
    } catch (err) {
        alert('Error saving resume: ' + err.message);
    }
}

async function handleSaveResumeFile(input) {
    if (!input.files || !input.files[0]) return;
    const file = input.files[0];
    if (!file.name.toLowerCase().endsWith('.pdf')) {
        input.value = '';
        return alert('Resume upload only accepts PDF files (.pdf).');
    }
    const pdfNameEl = document.getElementById('cand-pdf-file-name');
    if (pdfNameEl) pdfNameEl.innerText = `Parsing ${file.name}...`;

    const formData = new FormData();
    formData.append('file', file);
    try {
        if (currentUser) {
            const { ok, data } = await fetchJsonSafe('/api/profile/resume', {
                method: 'POST',
                headers: { 'X-CSRF-Token': csrfToken },
                body: formData
            });
            if (ok && data.success && data.resume) {
                savedResume = data.resume;
                const candInput = document.getElementById('decision-cand-text');
                if (candInput && data.resume.raw_text) candInput.value = data.resume.raw_text;
                if (pdfNameEl) pdfNameEl.innerText = `✓ Ready: ${file.name}`;
                const savedStatus = document.getElementById('saved-resume-status');
                if (savedStatus) savedStatus.classList.remove('hidden');
            } else {
                if (pdfNameEl) pdfNameEl.innerText = '';
                alert(data?.error?.message || 'Could not parse PDF resume.');
            }
        } else {
            const { ok, data } = await fetchJsonSafe('/upload_resume', {
                method: 'POST',
                body: formData
            });
            if (ok && data.success) {
                const candInput = document.getElementById('decision-cand-text');
                const parsedText = data.raw_text || (data.candidate_profile?.skills || []).join(', ');
                if (candInput) candInput.value = parsedText;
                if (pdfNameEl) pdfNameEl.innerText = `✓ Ready: ${file.name}`;
            } else {
                if (pdfNameEl) pdfNameEl.innerText = '';
                alert(data?.error?.message || 'Could not parse PDF resume.');
            }
        }
    } catch (err) {
        if (pdfNameEl) pdfNameEl.innerText = '';
        alert('Error uploading PDF resume: ' + err.message);
    } finally {
        input.value = '';
    }
}

async function loadUserHistory() {
    const list = document.getElementById('user-history-list');
    if (!list || !currentUser) return;
    try {
        const { ok, data } = await fetchJsonSafe('/api/profile/history', { method: 'GET' });
        if (!ok || !data.success) return;
        const items = data.history || [];
        if (items.length === 0) {
            list.innerHTML = '<p style="color:var(--worthy-text-muted); font-size:0.92rem;">No saved job checks yet. Verify a job above while signed in to save it here.</p>';
            return;
        }
        list.innerHTML = items.map(item => {
            const idn = item.job_identity || {};
            const snap = item.prediction_snapshot || {};
            return `<div style="padding:14px 16px; border:1px solid var(--worthy-border); border-radius:12px; display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:8px;">
                <div>
                    <strong>${escapeHtml(idn.job_title || 'Job')}</strong> — <span style="color:var(--worthy-text-muted);">${escapeHtml(idn.company_name || 'Not specified')}</span><br>
                    <span style="font-size:0.82rem; color:var(--worthy-text-muted);">${escapeHtml(item.created_at || '')} • Safety: ${escapeHtml(snap.safety_score ?? '-')}/100 • Fit: ${escapeHtml(snap.candidate_match_score ?? '-')}%</span>
                </div>
                <span style="font-weight:700; font-size:0.88rem;">${escapeHtml(snap.verdict || '')}</span>
            </div>`;
        }).join('');
    } catch (e) {}
}

function initGateInteractions() {
    const pane = document.getElementById('gate-scene-pane');
    const pw = document.getElementById('auth-password');
    const email = document.getElementById('auth-email');
    const nameEl = document.getElementById('auth-name');

    if (pw && pane) {
        pw.addEventListener('focus', () => {
            pane.classList.remove('gate-error');
            pane.classList.add('gate-covering-eyes');
            setGateBubble("I promise I'm not peeking! 🙈");
        });
        pw.addEventListener('blur', () => {
            pane.classList.remove('gate-covering-eyes');
        });
    }
    if (email && pane) {
        email.addEventListener('focus', () => {
            pane.classList.remove('gate-covering-eyes', 'gate-error');
            setGateBubble('Checking your email pass...');
        });
    }
    if (nameEl && pane) {
        nameEl.addEventListener('focus', () => {
            pane.classList.remove('gate-covering-eyes', 'gate-error');
            setGateBubble('Nice to meet you! What should I call you?');
        });
    }
}

let heroAnimRunning = true;

function updateHeroPlayPauseIcon() {
    const icon = document.getElementById('hero-play-pause-icon');
    const btn = document.getElementById('hero-play-pause-btn');
    const banner = document.getElementById('apple-hero-banner');
    if (banner) {
        banner.classList.toggle('hero-paused', !heroAnimRunning);
    }
    if (icon) {
        icon.classList.toggle('fa-pause', heroAnimRunning);
        icon.classList.toggle('fa-play', !heroAnimRunning);
    }
    if (btn) {
        btn.setAttribute('aria-label', heroAnimRunning ? 'Pause hero animation' : 'Play hero animation');
    }
}

function toggleHeroAnimation() {
    heroAnimRunning = !heroAnimRunning;
    updateHeroPlayPauseIcon();
}

function initHeroBanner() {
    const banner = document.getElementById('apple-hero-banner');
    if (!banner) return;

    const reducedMotion = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    if (reducedMotion) {
        heroAnimRunning = false;
    }
    updateHeroPlayPauseIcon();
}

function initScrollReveals() {
    const items = document.querySelectorAll('.reveal-on-scroll');
    if (!('IntersectionObserver' in window)) {
        items.forEach(el => el.classList.add('is-visible'));
        return;
    }
    const obs = new IntersectionObserver((entries) => {
        entries.forEach(entry => {
            if (entry.isIntersecting) {
                entry.target.classList.add('is-visible');
                obs.unobserve(entry.target);
            }
        });
    }, { threshold: 0.08 });
    items.forEach(el => obs.observe(el));
}

document.addEventListener('DOMContentLoaded', () => {
    initGateInteractions();
    initHeroBanner();
    initScrollReveals();
    loadAuthState();
    loadRoadmap('backend-python');
});

// ==========================================================================
// Phase C1: ATS Checker & ATS Resume Maker
// ==========================================================================

let lastBuiltResumeText = '';

function switchAtsTab(tab) {
    const isChecker = tab === 'checker';
    document.getElementById('ats-tab-checker')?.classList.toggle('active', isChecker);
    document.getElementById('ats-tab-builder')?.classList.toggle('active', !isChecker);
    document.getElementById('ats-panel-checker')?.classList.toggle('hidden', !isChecker);
    document.getElementById('ats-panel-builder')?.classList.toggle('hidden', isChecker);
}

async function handleAtsScore(e) {
    e.preventDefault();
    const pdfInput = document.getElementById('ats-pdf-file');
    const jobDesc = (document.getElementById('ats-jd-text')?.value || '').trim();
    const box = document.getElementById('ats-score-result');
    if (!box) return;

    if (!pdfInput || !pdfInput.files || pdfInput.files.length === 0) {
        return alert('Please select a PDF resume (.pdf) to run the ATS check.');
    }
    const file = pdfInput.files[0];
    if (!file.name.toLowerCase().endsWith('.pdf')) {
        return alert('ATS Score Checker only accepts PDF files (.pdf).');
    }

    const formData = new FormData();
    formData.append('file', file);
    if (jobDesc) formData.append('job_description', jobDesc);

    try {
        const { ok, data } = await fetchJsonSafe('/api/ats/score', {
            method: 'POST',
            body: formData
        });
        if (!ok || !data.success) {
            box.classList.remove('hidden');
            box.innerHTML = `<span style="color:#B91C1C;">${escapeHtml(data?.error?.message || data?.error || 'Could not score PDF resume.')}</span>`;
            return;
        }
        const bd = data.breakdown || {};
        const matched = (data.matched_keywords || []).map(escapeHtml).join(', ') || 'None';
        const missing = (data.missing_keywords || []).map(escapeHtml).join(', ') || 'None';
        const imps = (data.improvements || []).map(i => `<li>${escapeHtml(i)}</li>`).join('') || '<li>Great job! No critical ATS issues found.</li>';

        box.classList.remove('hidden');
        box.innerHTML = `
            <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:10px; margin-bottom:12px;">
                <div>
                    <span style="font-size:1.9rem; font-weight:800; color:var(--worthy-accent);">${escapeHtml(data.ats_score)}/100</span>
                    <span style="margin-left:10px; font-weight:700; padding:4px 12px; border-radius:980px; background:var(--worthy-purple); color:var(--worthy-purple-text);">${escapeHtml(data.grade)}</span>
                </div>
                <span style="font-size:0.84rem; color:var(--worthy-text-muted);">${escapeHtml(data.filename || 'PDF')} • ${escapeHtml(data.word_count)} words (${escapeHtml(data.extraction_method || 'PDF')})</span>
            </div>
            <div style="display:grid; grid-template-columns:repeat(4, 1fr); gap:10px; margin-bottom:14px; font-size:0.86rem;">
                <div style="background:var(--worthy-bg); padding:10px; border-radius:10px;"><strong>Completeness</strong><br>${escapeHtml(bd.completeness?.score)}/${escapeHtml(bd.completeness?.max)}</div>
                <div style="background:var(--worthy-bg); padding:10px; border-radius:10px;"><strong>Keywords</strong><br>${escapeHtml(bd.keywords?.score)}/${escapeHtml(bd.keywords?.max)}</div>
                <div style="background:var(--worthy-bg); padding:10px; border-radius:10px;"><strong>Impact &amp; Verbs</strong><br>${escapeHtml(bd.impact?.score)}/${escapeHtml(bd.impact?.max)}</div>
                <div style="background:var(--worthy-bg); padding:10px; border-radius:10px;"><strong>Formatting</strong><br>${escapeHtml(bd.formatting?.score)}/${escapeHtml(bd.formatting?.max)}</div>
            </div>
            <p style="font-size:0.9rem; margin-bottom:6px;"><strong>Matched Keywords:</strong> ${matched}</p>
            ${data.has_target_jd ? `<p style="font-size:0.9rem; margin-bottom:10px; color:#B91C1C;"><strong>Missing Target Keywords:</strong> ${missing}</p>` : ''}
            <div style="font-size:0.9rem;"><strong>ATS Recommendations:</strong><ul style="padding-left:20px; margin-top:4px;">${imps}</ul></div>
        `;
    } catch (err) {
        box.classList.remove('hidden');
        box.innerHTML = `<span style="color:#B91C1C;">Error running ATS check: ${escapeHtml(err.message)}</span>`;
    }
}

function selectResumeTemplate(templateId, btn) {
    const hidden = document.getElementById('rb-template');
    if (hidden) hidden.value = templateId;
    document.querySelectorAll('#rb-template-selector .rb-template-pill').forEach(el => {
        el.classList.remove('active');
    });
    if (btn) btn.classList.add('active');
    const paper = document.getElementById('rb-preview-paper');
    if (paper && !document.getElementById('rb-preview-box')?.classList.contains('hidden')) {
        renderResumeVisualPreview(getBuilderPayload());
    }
}

function renderResumeVisualPreview(payload) {
    const paper = document.getElementById('rb-preview-paper');
    if (!paper) return;
    const tmpl = payload.template || 'classic_ats';
    paper.className = `rb-preview-paper rb-theme-${tmpl}`;
    const contact = [payload.email, payload.phone, payload.location, payload.linkedin]
        .map(s => (s || '').trim()).filter(Boolean).join(' | ');
    const toList = (txt) => (txt || '').split('\n').map(l => l.replace(/^[-•*]\s*/, '').trim()).filter(Boolean);
    const headings = {
        classic_ats: ['SUMMARY', 'TECHNICAL SKILLS', 'EXPERIENCE', 'PROJECTS', 'EDUCATION', 'CERTIFICATIONS'],
        modern_tech: ['PROFESSIONAL SUMMARY', 'CORE COMPETENCIES & STACK', 'PROFESSIONAL EXPERIENCE', 'KEY ENGINEERING PROJECTS', 'EDUCATION', 'CERTIFICATIONS'],
        executive_clean: ['EXECUTIVE PROFILE', 'AREAS OF EXPERTISE', 'CAREER EXPERIENCE', 'SELECTED INITIATIVES', 'EDUCATION & CREDENTIALS', 'CERTIFICATIONS & HONORS'],
    }[tmpl] || ['SUMMARY', 'TECHNICAL SKILLS', 'EXPERIENCE', 'PROJECTS', 'EDUCATION', 'CERTIFICATIONS'];

    let html = `<h3>${escapeHtml(payload.name || 'Candidate Name')}</h3>`;
    if (payload.target_role) html += `<div class="rb-p-role">${escapeHtml(payload.target_role)}</div>`;
    if (contact) html += `<div class="rb-p-contact">${escapeHtml(contact)}</div>`;
    if (payload.summary?.trim()) html += `<h4>${headings[0]}</h4><p>${escapeHtml(payload.summary.trim())}</p>`;
    if (payload.skills?.trim()) html += `<h4>${headings[1]}</h4><p>${escapeHtml(payload.skills.trim())}</p>`;
    const exp = toList(payload.experience);
    if (exp.length) html += `<h4>${headings[2]}</h4><ul>${exp.map(i => `<li>${escapeHtml(i)}</li>`).join('')}</ul>`;
    const proj = toList(payload.projects);
    if (proj.length) html += `<h4>${headings[3]}</h4><ul>${proj.map(i => `<li>${escapeHtml(i)}</li>`).join('')}</ul>`;
    const edu = toList(payload.education);
    if (edu.length) html += `<h4>${headings[4]}</h4><ul>${edu.map(i => `<li>${escapeHtml(i)}</li>`).join('')}</ul>`;
    const certs = toList(payload.certifications);
    if (certs.length) html += `<h4>${headings[5]}</h4><ul>${certs.map(i => `<li>${escapeHtml(i)}</li>`).join('')}</ul>`;
    paper.innerHTML = html;
}

function getBuilderPayload() {
    return {
        template: document.getElementById('rb-template')?.value || 'classic_ats',
        name: document.getElementById('rb-name')?.value || '',
        target_role: document.getElementById('rb-role')?.value || '',
        email: document.getElementById('rb-email')?.value || '',
        phone: document.getElementById('rb-phone')?.value || '',
        location: document.getElementById('rb-location')?.value || '',
        linkedin: document.getElementById('rb-linkedin')?.value || '',
        summary: document.getElementById('rb-summary')?.value || '',
        skills: document.getElementById('rb-skills')?.value || '',
        experience: document.getElementById('rb-experience')?.value || '',
        projects: document.getElementById('rb-projects')?.value || '',
        education: document.getElementById('rb-education')?.value || '',
        certifications: document.getElementById('rb-certs')?.value || '',
        target_jd: document.getElementById('ats-jd-text')?.value || ''
    };
}

function prefillResumeBuilder() {
    const prof = savedResume?.candidate_profile;
    if (!prof && !currentUser) {
        return alert('Sign in and save your resume first to auto-fill your profile.');
    }
    if (currentUser?.name && !document.getElementById('rb-name').value) {
        document.getElementById('rb-name').value = currentUser.name;
    }
    if ((prof?.email || currentUser?.email) && !document.getElementById('rb-email').value) {
        document.getElementById('rb-email').value = prof?.email || currentUser.email;
    }
    if (prof?.phone) document.getElementById('rb-phone').value = prof.phone;
    if (Array.isArray(prof?.skills) && prof.skills.length > 0) {
        document.getElementById('rb-skills').value = prof.skills.join(', ');
    }
    if (Array.isArray(prof?.projects) && prof.projects.length > 0) {
        document.getElementById('rb-projects').value = prof.projects.join('\n');
    }
    if (Array.isArray(prof?.certifications) && prof.certifications.length > 0) {
        document.getElementById('rb-certs').value = prof.certifications.join('\n');
    }
}

async function handleBuildResume(e) {
    e.preventDefault();
    const payload = getBuilderPayload();
    try {
        const { ok, data } = await fetchJsonSafe('/api/resume/build', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload)
        });
        if (!ok || !data.success) {
            return alert(data?.error?.message || 'Could not build resume.');
        }
        lastBuiltResumeText = data.resume_text || '';
        const box = document.getElementById('rb-preview-box');
        const badge = document.getElementById('rb-ats-badge');
        if (box) box.classList.remove('hidden');
        if (badge && data.ats_report) {
            const tmplLabel = data.template_name ? ` • ${data.template_name}` : '';
            badge.innerText = `ATS Score: ${data.ats_report.ats_score}/100 (${data.ats_report.grade})${tmplLabel} • < 10 MB Ready`;
        }
        renderResumeVisualPreview(payload);
    } catch (err) {
        alert('Error building resume: ' + err.message);
    }
}

async function exportBuiltResume(format) {
    const payload = getBuilderPayload();
    if (!payload.name.trim() || !payload.email.trim()) {
        return alert('Please enter at least your Name and Email before downloading.');
    }
    payload.format = format;
    try {
        const resp = await fetch('/api/resume/export', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload)
        });
        if (!resp.ok) return alert('Failed to export resume.');
        const blob = await resp.blob();
        const url = window.URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = url;
        a.download = `worthy_ats_resume.${format}`;
        document.body.appendChild(a);
        a.click();
        a.remove();
        window.URL.revokeObjectURL(url);
    } catch (err) {
        alert('Export error: ' + err.message);
    }
}

function useBuiltResumeInChecker() {
    if (!lastBuiltResumeText) return;
    const mainCand = document.getElementById('decision-cand-text');
    if (mainCand) mainCand.value = lastBuiltResumeText;
    const pdfNameEl = document.getElementById('cand-pdf-file-name');
    if (pdfNameEl) pdfNameEl.innerText = '✓ Loaded from Resume Maker';
    scrollToInput();
}

// ==========================================================================
// Phase C2: roadmap.sh-style Interactive Job Roadmaps & Resources
// ==========================================================================

let activeRoadmapData = null;
let activeRoadmapSlug = 'backend-python';
let activeRoadmapLevel = 'beginner';
let activeRoadmapNodeId = null;

function getGuestProgress(slug) {
    try {
        return JSON.parse(localStorage.getItem(`worthy_rm_${slug}`) || '{}');
    } catch (e) {
        return {};
    }
}

function saveGuestProgress(slug, nodeId, status) {
    try {
        const cur = getGuestProgress(slug);
        cur[nodeId] = status;
        localStorage.setItem(`worthy_rm_${slug}`, JSON.stringify(cur));
    } catch (e) {}
}

function findNodeInRoadmap(nodeId) {
    if (!activeRoadmapData || !activeRoadmapData.stages) return null;
    for (const st of activeRoadmapData.stages) {
        for (const nd of (st.nodes || [])) {
            if (nd.id === nodeId) return nd;
        }
    }
    return null;
}

function renderCurrentRoadmap() {
    const box = document.getElementById('roadmap-content-box');
    const rm = activeRoadmapData;
    if (!box || !rm) return;

    const guestMap = currentUser ? {} : getGuestProgress(rm.slug);
    let total = 0;
    let done = 0;

    const stagesHtml = (rm.stages || []).map(st => {
        const nodesHtml = (st.nodes || []).map(nd => {
            total += 1;
            const status = (!currentUser && guestMap[nd.id]) ? guestMap[nd.id] : (nd.status || 'todo');
            nd._effectiveStatus = status;
            if (status === 'done') done += 1;

            const icon = status === 'done' ? '✓' : (status === 'in_progress' ? '⏳' : (status === 'skip' ? '—' : '○'));
            const optClass = nd.priority === 'optional' ? 'rm-node-optional' : '';
            const statusClass = `rm-node-${status}`;
            const resumeTag = nd.from_resume ? ' • In Resume' : '';
            return `
                <button type="button" class="rm-node ${optClass} ${statusClass}" data-click="openRoadmapNode('${escapeHtml(nd.id)}')">
                    <div class="rm-node-title">
                        <span>${escapeHtml(nd.title)}</span>
                        <span>${icon}</span>
                    </div>
                    <div class="rm-node-meta">${escapeHtml(nd.priority)} • ${escapeHtml((nd.subtopics || []).length)} topics${escapeHtml(resumeTag)}</div>
                </button>
            `;
        }).join('');

        return `
            <div class="rm-stage-block">
                <div class="rm-milestone-pill">${escapeHtml(st.stage)}</div>
                <div class="rm-nodes-grid">${nodesHtml}</div>
            </div>
        `;
    }).join('');

    const pct = total > 0 ? Math.round((done / total) * 100) : 0;

    box.innerHTML = `
        <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:10px;">
            <div>
                <h3 style="font-size:1.35rem; font-weight:800;">${escapeHtml(rm.title)}</h3>
                <p style="font-size:0.92rem; color:var(--worthy-text-muted);">${escapeHtml(rm.summary)} (~${escapeHtml(rm.estimated_weeks)} weeks)</p>
            </div>
            <span style="font-size:0.9rem; font-weight:800; padding:6px 14px; border-radius:999px; background:var(--worthy-purple); color:var(--worthy-purple-text);">
                ${done}/${total} Done (${pct}%)
            </span>
        </div>
        <div class="rm-progress-track"><div class="rm-progress-fill" style="width:${pct}%;"></div></div>
        <div class="rm-legend">
            <span>🟢 <strong>✓ Done</strong> (Matched from resume or marked)</span>
            <span>🟡 <strong>⏳ In Progress</strong></span>
            <span>⚪ <strong>○ To Learn</strong></span>
            <span>┄ <strong>Dashed</strong> = Optional</span>
            <span style="margin-left:auto; color:#7E22CE; font-weight:600;">Click any node for resources &amp; progress</span>
        </div>
        <div class="rm-tree">${stagesHtml}</div>
    `;
}

function openRoadmapNode(nodeId) {
    const nd = findNodeInRoadmap(nodeId);
    if (!nd) return;
    activeRoadmapNodeId = nodeId;
    const effectiveStatus = nd._effectiveStatus || nd.status || 'todo';

    document.getElementById('rm-drawer-priority').innerText = (nd.priority || 'core').toUpperCase();
    document.getElementById('rm-drawer-title').innerText = nd.title || '';
    document.getElementById('rm-drawer-desc').innerText = nd.description || '';
    const tipEl = document.getElementById('rm-drawer-level-tip');
    if (tipEl) tipEl.innerText = nd.level_tip || '';

    document.querySelectorAll('#rm-drawer-status-btns .rm-status-btn').forEach(btn => {
        btn.classList.toggle('active', btn.dataset.status === effectiveStatus);
    });

    const subBox = document.getElementById('rm-drawer-subtopics');
    if (subBox) {
        subBox.innerHTML = (nd.subtopics || []).map(s =>
            `<span style="font-size:0.8rem; padding:4px 10px; border-radius:999px; background:#F1F5F9; color:#334155; font-weight:600;">${escapeHtml(s)}</span>`
        ).join('');
    }

    const resList = document.getElementById('rm-drawer-resources');
    if (resList) {
        resList.innerHTML = (nd.resources || []).map(r =>
            `<li><a href="${escapeHtml(safeHttpUrl(r.url))}" target="_blank" rel="noopener noreferrer" style="color:#7E22CE; font-weight:700;">${escapeHtml(r.name)}</a> <span style="font-size:0.78rem; color:var(--worthy-text-muted);">(${escapeHtml(r.type)})</span></li>`
        ).join('');
    }

    document.getElementById('roadmap-node-drawer')?.classList.remove('hidden');
}

function closeRoadmapDrawer() {
    document.getElementById('roadmap-node-drawer')?.classList.add('hidden');
    activeRoadmapNodeId = null;
}

async function setRoadmapNodeStatus(status) {
    if (!activeRoadmapNodeId || !activeRoadmapSlug) return;
    const nd = findNodeInRoadmap(activeRoadmapNodeId);
    if (!nd) return;

    nd.status = status;
    nd._effectiveStatus = status;

    if (currentUser) {
        try {
            await fetchJsonSafe(`/api/roadmaps/${encodeURIComponent(activeRoadmapSlug)}/progress`, {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                    'X-CSRF-Token': csrfToken
                },
                body: JSON.stringify({ node_id: activeRoadmapNodeId, status })
            });
        } catch (e) {}
    } else {
        saveGuestProgress(activeRoadmapSlug, activeRoadmapNodeId, status);
    }

    document.querySelectorAll('#rm-drawer-status-btns .rm-status-btn').forEach(btn => {
        btn.classList.toggle('active', btn.dataset.status === status);
    });
    renderCurrentRoadmap();
}

function setRoadmapLevel(level, btnEl) {
    activeRoadmapLevel = level;
    if (btnEl) {
        document.querySelectorAll('#roadmap-level-pills .mode-pill').forEach(b => b.classList.remove('active'));
        btnEl.classList.add('active');
    }
    loadRoadmap(activeRoadmapSlug || 'backend-python');
}

async function loadRoadmap(slug, btnEl) {
    activeRoadmapSlug = slug;
    if (btnEl) {
        document.querySelectorAll('#roadmap-role-pills .mode-pill').forEach(b => b.classList.remove('active'));
        btnEl.classList.add('active');
    }
    const box = document.getElementById('roadmap-content-box');
    if (!box) return;

    const skills = Array.isArray(savedResume?.candidate_profile?.skills) ? savedResume.candidate_profile.skills : [];
    try {
        const { ok, data } = await fetchJsonSafe(`/api/roadmaps/${encodeURIComponent(slug)}`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ skills, level: activeRoadmapLevel })
        });
        if (!ok || !data.success || !data.roadmap) {
            box.innerHTML = '<p style="color:#B91C1C;">Could not load roadmap.</p>';
            return;
        }
        activeRoadmapData = data.roadmap;
        renderCurrentRoadmap();
    } catch (err) {
        box.innerHTML = `<p style="color:#B91C1C;">Error loading roadmap: ${escapeHtml(err.message)}</p>`;
    }
}

// ==========================================================================
// New Useful Quick Tools Handlers
// ==========================================================================

async function handleToolOfferAudit(e) {
    e.preventDefault();
    const text = (document.getElementById('tool-offer-text')?.value || '').trim();
    const box = document.getElementById('tool-offer-result');
    if (!box) return;
    try {
        const { ok, data } = await fetchJsonSafe('/api/tools/offer-audit', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ text })
        });
        box.classList.remove('hidden');
        if (!ok || !data.success) {
            box.innerHTML = `<span style="color:#B91C1C;">${escapeHtml(data?.error?.message || 'Could not scan offer.')}</span>`;
            return;
        }
        const missing = (data.missing_clauses || []).map(escapeHtml).join(', ') || 'None — key clauses present';
        const flags = (data.red_flags || []).map(escapeHtml).join('; ') || 'No critical scam flags detected';
        box.innerHTML = `<strong>Offer Audit (${escapeHtml(data.risk_level)}):</strong><br>Safety Score: ${escapeHtml(data.safety_score)}/100 • Trust: ${escapeHtml(data.trust_status)}<br><strong>Signals:</strong> ${flags}<br><strong>Missing Clauses:</strong> ${missing}`;
    } catch (err) {
        box.classList.remove('hidden');
        box.innerHTML = `<span style="color:#B91C1C;">Error: ${escapeHtml(err.message)}</span>`;
    }
}

async function handleToolCtcBreakdown(e) {
    e.preventDefault();
    const ctc = parseFloat(document.getElementById('tool-ctc-lpa')?.value || '0');
    const varPct = parseFloat(document.getElementById('tool-ctc-var')?.value || '10');
    const box = document.getElementById('tool-ctc-result');
    if (!box) return;
    try {
        const { ok, data } = await fetchJsonSafe('/api/tools/ctc-breakdown', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ ctc_lpa: ctc, variable_pct: varPct })
        });
        box.classList.remove('hidden');
        if (!ok || !data.success) {
            box.innerHTML = `<span style="color:#B91C1C;">${escapeHtml(data?.error?.message || 'Invalid CTC.')}</span>`;
            return;
        }
        box.innerHTML = `<strong>Estimated Monthly In-Hand: Rs. ${Number(data.monthly_in_hand).toLocaleString()}</strong><br>Monthly Gross (Fixed): Rs. ${Number(data.monthly_gross).toLocaleString()}<br>Est. Annual Tax: Rs. ${Number(data.estimated_annual_tax).toLocaleString()} • Annual PF: Rs. ${Number(data.annual_pf_total).toLocaleString()}`;
    } catch (err) {
        box.classList.remove('hidden');
        box.innerHTML = `<span style="color:#B91C1C;">Error: ${escapeHtml(err.message)}</span>`;
    }
}

async function handleToolInterviewPrep(e) {
    e.preventDefault();
    const role_slug = document.getElementById('tool-prep-role')?.value || 'backend-python';
    const level = document.getElementById('tool-prep-level')?.value || 'intermediate';
    const skills = (document.getElementById('tool-prep-skills')?.value || '').trim();
    const box = document.getElementById('tool-prep-result');
    if (!box) return;
    try {
        const { ok, data } = await fetchJsonSafe('/api/tools/interview-prep', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ role_slug, level, skills })
        });
        box.classList.remove('hidden');
        if (!ok || !data.success) {
            box.innerHTML = `<span style="color:#B91C1C;">${escapeHtml(data?.error?.message || 'Could not generate prep.')}</span>`;
            return;
        }
        const qs = (data.questions || []).map(q => `<li>${escapeHtml(q)}</li>`).join('');
        const miss = (data.focus_missing_skills || []).map(escapeHtml).join(', ') || 'None';
        box.innerHTML = `<strong>${escapeHtml(data.role_title)} (${escapeHtml(data.level)}):</strong> Readiness ${escapeHtml(data.readiness_pct)}%<br><strong>Focus Skills:</strong> ${miss}<ul style="padding-left:18px; margin-top:6px;">${qs}</ul>`;
    } catch (err) {
        box.classList.remove('hidden');
        box.innerHTML = `<span style="color:#B91C1C;">Error: ${escapeHtml(err.message)}</span>`;
    }
}

// Standalone Resume Parser Handler
async function handleStandaloneResume(e) {
    e.preventDefault();
    const text = document.getElementById('tool-resume-text').value.trim();
    const resultBox = document.getElementById('tool-resume-result');
    if (!text) return alert('Please enter resume text.');

    try {
        const { ok, data: res } = await fetchJsonSafe('/upload_resume', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ text })
        });
        if (ok && res.success && res.candidate_profile) {
            const prof = res.candidate_profile;
            const skillsText = Array.isArray(prof.skills) && prof.skills.length > 0
                ? prof.skills.map(escapeHtml).join(', ')
                : 'None detected';
            resultBox.classList.remove('hidden');
            resultBox.innerHTML = `<strong>Candidate Profile Parsed:</strong><br>Experience Level: ${escapeHtml(prof.experience_level || 'Entry Level')} (${escapeHtml(prof.years_of_experience ?? 0)} yrs)<br>Skills: ${skillsText}`;
        } else {
            const msg = res?.error?.message || res?.error || 'Resume parsing error';
            resultBox.classList.remove('hidden');
            resultBox.innerHTML = `<span style="color:#B91C1C;">${escapeHtml(msg)}</span>`;
        }
    } catch (err) {
        resultBox.classList.remove('hidden');
        resultBox.innerHTML = `<span style="color:#B91C1C;">Unable to parse resume right now (${escapeHtml(err.message)}).</span>`;
    }
}

// Standalone Salary Checker Handler
async function handleStandaloneSalary(e) {
    e.preventDefault();
    const exp = document.getElementById('tool-sal-exp').value;
    const resultBox = document.getElementById('tool-salary-result');
    if (exp === '' || isNaN(parseFloat(exp))) return alert('Please enter experience years.');

    try {
        const { ok, data: res } = await fetchJsonSafe('/predict_salary', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ years_of_experience: parseFloat(exp) })
        });
        if (ok && res.success && res.salary_analysis) {
            const sal = res.salary_analysis;
            resultBox.classList.remove('hidden');
            resultBox.innerHTML = `<strong>Estimated Market Salary (${escapeHtml(res.experience_level)}):</strong><br>Expected Range: ${escapeHtml(sal.expected_range_lpa)}<br>Point Estimate: ${escapeHtml(sal.predicted_salary_lpa)} (${escapeHtml(sal.monthly_estimated)})`;
        } else {
            const msg = res?.error?.message || res?.error || 'Salary calculation error';
            resultBox.classList.remove('hidden');
            resultBox.innerHTML = `<span style="color:#B91C1C;">${escapeHtml(msg)}</span>`;
        }
    } catch (err) {
        resultBox.classList.remove('hidden');
        resultBox.innerHTML = `<span style="color:#B91C1C;">Unable to estimate salary right now (${escapeHtml(err.message)}).</span>`;
    }
}

// Standalone Fake Job Audit Handler
async function handleStandaloneFake(e) {
    e.preventDefault();
    const title = document.getElementById('tool-fake-title').value.trim();
    const company = document.getElementById('tool-fake-company').value.trim();
    const resultBox = document.getElementById('tool-fake-result');

    try {
        const { ok, data: res } = await fetchJsonSafe('/detect_fake', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ job_title: title, company_name: company })
        });
        if (ok && res.success && res.safety_analysis) {
            const safety = res.safety_analysis;
            const trust = res.trust_analysis || {};
            const flags = Array.isArray(safety.red_flags) && safety.red_flags.length > 0
                ? `<br>Signals: ${safety.red_flags.slice(0, 3).map(escapeHtml).join('; ')}`
                : '';
            resultBox.classList.remove('hidden');
            resultBox.innerHTML = `<strong>Safety Audit Result:</strong><br>Risk Level: ${escapeHtml(safety.risk_level)} (Safety Score: ${escapeHtml(safety.job_safety_score)}/100)<br>Trust Status: ${escapeHtml(trust.verification_status || 'UNVERIFIED')} | Company: ${escapeHtml(company)}${flags}`;
        } else {
            const msg = res?.error?.message || res?.error || 'Safety audit error';
            resultBox.classList.remove('hidden');
            resultBox.innerHTML = `<span style="color:#B91C1C;">${escapeHtml(msg)}</span>`;
        }
    } catch (err) {
        resultBox.classList.remove('hidden');
        resultBox.innerHTML = `<span style="color:#B91C1C;">Unable to run safety audit right now (${escapeHtml(err.message)}).</span>`;
    }
}

// ==========================================================================
// Phase D: Worthy AI Career Assistant
// ==========================================================================

let agentHistory = [];

function toggleAgentDrawer() {
    const drawer = document.getElementById('agent-drawer');
    if (drawer) {
        drawer.classList.toggle('hidden');
        if (!drawer.classList.contains('hidden')) {
            document.getElementById('agent-input')?.focus();
        }
    }
}

document.addEventListener('keydown', (ev) => {
    if (ev.key === 'Escape') {
        const drawer = document.getElementById('agent-drawer');
        if (drawer && !drawer.classList.contains('hidden')) {
            drawer.classList.add('hidden');
        }
    }
});

function linkifyWorthyTools(htmlStr) {
    const toolMap = [
        ['Verify Job', 'verify'],
        ['ATS Checker', 'ats'],
        ['Resume Maker', 'resume'],
        ['Roadmaps', 'roadmap'],
        ['Quick Tools', 'tools'],
        ['My Checks', 'history'],
    ];
    let res = htmlStr;
    toolMap.forEach(([label, slug]) => {
        const rx = new RegExp(`(?:<strong>)?(${label})(?:<\\/strong>)?`, 'g');
        res = res.replace(rx, `<button type="button" class="agent-inline-link" data-click="navigateFromCoach('${slug}')">$1 ↗</button>`);
    });
    return res;
}

function navigateFromCoach(slug) {
    if (typeof openServiceView === 'function') {
        openServiceView(slug);
    }
    const drawer = document.getElementById('agent-drawer');
    if (drawer && window.innerWidth < 768) {
        drawer.classList.add('hidden');
    }
}

function formatAgentInline(escapedText) {
    let out = escapedText
        .replace(/`([^`]+)`/g, '<code>$1</code>')
        .replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>')
        .replace(/__([^_]+)__/g, '<strong>$1</strong>')
        .replace(/(^|[^*])\*([^*\n]+)\*(?!\*)/g, '$1<em>$2</em>');
    // Strip any stray unmatched markdown asterisks/pipes
    return linkifyWorthyTools(out.replace(/\*\*/g, ''));
}

function formatAgentReplyHtml(rawText) {
    const safe = escapeHtml(String(rawText || '').replace(/\r\n/g, '\n').trim());
    if (!safe) return '';
    const lines = safe.split('\n');
    const html = [];
    let listType = null;
    let tableHeaders = null;

    const closeList = () => {
        if (listType) {
            html.push(`</${listType}>`);
            listType = null;
        }
    };

    for (let i = 0; i < lines.length; i++) {
        const line = lines[i].trim();
        if (!line || /^[-*_]{3,}$/.test(line)) {
            closeList();
            tableHeaders = null;
            continue;
        }

        // Convert Markdown tables into clean bulleted cards instead of raw pipes
        if (line.startsWith('|') && line.endsWith('|')) {
            const cells = line.slice(1, -1).split('|').map(c => c.trim());
            const isSeparator = cells.every(c => /^:?-{2,}:?$/.test(c));
            if (isSeparator) continue;
            if (!tableHeaders) {
                tableHeaders = cells;
                continue;
            }
            if (listType !== 'ul') {
                closeList();
                html.push('<ul>');
                listType = 'ul';
            }
            const parts = cells.map((cell, idx) => {
                const formatted = formatAgentInline(cell);
                if (idx === 0) return `<strong>${formatted}</strong>`;
                const hdr = tableHeaders[idx] ? `${formatAgentInline(tableHeaders[idx])}: ` : '';
                return `${hdr}${formatted}`;
            }).filter(Boolean);
            html.push(`<li>${parts.join(' — ')}</li>`);
            continue;
        }
        tableHeaders = null;

        const headingMatch = line.match(/^#{1,4}\s+(.+)$/);
        if (headingMatch) {
            closeList();
            html.push(`<h4>${formatAgentInline(headingMatch[1])}</h4>`);
            continue;
        }

        const ulMatch = line.match(/^[-*•]\s+(.+)$/);
        if (ulMatch) {
            if (listType !== 'ul') {
                closeList();
                html.push('<ul>');
                listType = 'ul';
            }
            html.push(`<li>${formatAgentInline(ulMatch[1])}</li>`);
            continue;
        }

        const olMatch = line.match(/^\d+[.)]\s+(.+)$/);
        if (olMatch) {
            if (listType !== 'ol') {
                closeList();
                html.push('<ol>');
                listType = 'ol';
            }
            html.push(`<li>${formatAgentInline(olMatch[1])}</li>`);
            continue;
        }

        closeList();
        html.push(`<p>${formatAgentInline(line)}</p>`);
    }
    closeList();
    return html.join('');
}

function appendAgentMessage(role, text) {
    const list = document.getElementById('agent-messages');
    if (!list) return;
    const div = document.createElement('div');
    div.className = `agent-msg ${role === 'user' ? 'agent-msg-user' : 'agent-msg-bot'}`;
    if (role === 'user') {
        div.textContent = text;
    } else {
        div.innerHTML = formatAgentReplyHtml(text);
    }
    list.appendChild(div);
    list.scrollTop = list.scrollHeight;
}

function sendAgentPrompt(promptText) {
    const input = document.getElementById('agent-input');
    if (input) {
        input.value = promptText;
        handleAgentSend({ preventDefault: () => {} });
    }
}

function clearAgentChat() {
    agentHistory = [];
    const list = document.getElementById('agent-messages');
    if (list) {
        list.innerHTML = `<div class="agent-msg agent-msg-bot"><p>Hi, I'm Aria—your Worthy career guide. Ask me about verifying a job, ATS resume templates, salary expectations, or your skill roadmap.</p></div>`;
    }
}

function showAgentTyping() {
    const list = document.getElementById('agent-messages');
    if (!list) return null;
    const div = document.createElement('div');
    div.className = 'agent-msg agent-msg-bot';
    div.id = 'agent-typing-indicator';
    div.innerHTML = '<div class="agent-typing-dots"><span></span><span></span><span></span></div>';
    list.appendChild(div);
    list.scrollTop = list.scrollHeight;
    return div;
}

async function handleAgentSend(e) {
    if (e && e.preventDefault) e.preventDefault();
    const input = document.getElementById('agent-input');
    const btn = document.getElementById('agent-send-btn');
    const text = (input?.value || '').trim();
    if (!text) return;

    appendAgentMessage('user', text);
    input.value = '';
    if (btn) btn.disabled = true;
    const typingEl = showAgentTyping();

    try {
        const { ok, data } = await fetchJsonSafe('/api/agent/chat', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                'X-CSRF-Token': csrfToken
            },
            body: JSON.stringify({
                message: text,
                history: agentHistory,
                roadmap_slug: activeRoadmapSlug || 'backend-python',
                roadmap_level: activeRoadmapLevel || 'beginner'
            })
        });
        if (typingEl) typingEl.remove();
        if (!ok || !data.success) {
            appendAgentMessage('assistant', data?.error?.message || 'Aria is unavailable right now.');
        } else {
            appendAgentMessage('assistant', data.reply);
            agentHistory.push({ role: 'user', content: text });
            agentHistory.push({ role: 'assistant', content: data.reply });
            if (agentHistory.length > 12) agentHistory = agentHistory.slice(-12);
        }
    } catch (err) {
        if (typingEl) typingEl.remove();
        appendAgentMessage('assistant', 'Unable to reach Aria right now.');
    } finally {
        if (btn) btn.disabled = false;
        input?.focus();
    }
}

// ==========================================================================
// Strict CSP Event Delegator (Zero inline script / eval required)
// ==========================================================================
const WORTHY_ACTIONS = {
    clearAgentChat,
    closeRoadmapDrawer,
    continueAsGuestWithGate,
    exportBuiltResume,
    handleAgentSend,
    handleAtsScore,
    handleAuthSubmit,
    handleBuildResume,
    handleDecisionSubmit,
    handleLogout,
    handleSaveResumeFile,
    handleToolCtcBreakdown,
    handleToolInterviewPrep,
    handleToolOfferAudit,
    loadRoadmap,
    loadUserHistory,
    navigateFromCoach,
    openAuthModal,
    openRoadmapNode,
    openServiceView,
    prefillResumeBuilder,
    scrollToInput,
    selectResumeTemplate,
    sendAgentPrompt,
    setRoadmapLevel,
    setRoadmapNodeStatus,
    submitAdaptiveFeedback,
    switchAtsTab,
    switchAuthTab,
    switchInputMode,
    toggleAccordion,
    toggleAgentDrawer,
    updateFileLabel,
    useBuiltResumeInChecker,
};

function _parseActionArgs(rawArgs, el, ev) {
    if (!rawArgs.trim()) return [];
    return rawArgs.split(',').map((token) => {
        const t = token.trim();
        if (t === 'this') return el;
        if (t === 'event') return ev;
        if (t === 'true') return true;
        if (t === 'false') return false;
        if (t === 'null') return null;
        if ((t.startsWith("'") && t.endsWith("'")) || (t.startsWith('"') && t.endsWith('"'))) {
            return t.slice(1, -1);
        }
        return t;
    });
}

function _runWorthyExpr(expr, el, ev) {
    if (!expr) return;
    const trimmed = expr.trim();
    if (trimmed === 'if(event.target===this) closeRoadmapDrawer()') {
        if (ev.target === el) closeRoadmapDrawer();
        return;
    }
    const clickTarget = trimmed.match(/^document\.getElementById\(['"]([^'"]+)['"]\)\.click\(\)$/);
    if (clickTarget) {
        document.getElementById(clickTarget[1])?.click();
        return;
    }
    const callMatch = trimmed.match(/^([a-zA-Z0-9_]+)\((.*)\)$/);
    if (!callMatch) return;
    const fn = WORTHY_ACTIONS[callMatch[1]];
    if (typeof fn === 'function') {
        fn(..._parseActionArgs(callMatch[2], el, ev));
    }
}

document.addEventListener('click', (ev) => {
    const el = ev.target.closest('[data-click]');
    if (!el) return;
    if (el.tagName === 'A' && (el.getAttribute('href') || '').startsWith('javascript:')) {
        ev.preventDefault();
    }
    _runWorthyExpr(el.getAttribute('data-click'), el, ev);
});

document.addEventListener('submit', (ev) => {
    const form = ev.target.closest('[data-submit]');
    if (!form) return;
    ev.preventDefault();
    _runWorthyExpr(form.getAttribute('data-submit'), form, ev);
});

document.addEventListener('change', (ev) => {
    const el = ev.target.closest('[data-change]');
    if (!el) return;
    _runWorthyExpr(el.getAttribute('data-change'), el, ev);
});

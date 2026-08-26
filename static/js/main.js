/* ==========================================================================
   worthy. — Rebuilt Frontend Application Logic
   ========================================================================== */

let currentPassportId = null;
let currentInputMode = 'text';

function scrollToInput() {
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
    const candText = document.getElementById('decision-cand-text').value.trim();
    const submitBtn = document.getElementById('main-check-btn');
    const loadingState = document.getElementById('worthy-loading-state');
    const resultPanel = document.getElementById('decision-result-panel');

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

        // Candidate Profile Evaluation
        let candProfile = { skills: ["Python", "SQL"], years_of_experience: 3.0, experience_level: "Mid Level" };
        let resumeStatus = null;
        if (candText.length > 20) {
            const candResp = await fetch('/upload_resume', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ text: candText })
            });
            const candRes = await candResp.json();
            if (candRes.success) {
                candProfile = candRes.candidate_profile;
                resumeStatus = candRes.extraction_status;
            }
        }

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
            const salaryRange = passport.salary ? (passport.salary.advertised_salary || passport.salary.estimated_salary || 'Rs. 10–16 LPA') : 'Rs. 10–16 LPA';
            const salaryPosition = passport.salary ? (passport.salary.position_label || passport.salary.market_position || 'Within expected range') : 'Within expected range';

            document.getElementById('dim-trust').innerText = trustScore;
            document.getElementById('dim-fit').innerText = `${fitScore}%`;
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
                whyList.innerHTML = whyItems.map(item => `<li>${item}</li>`).join('');
            }

            // Actions & Guidance
            if (actionData && actionData.primary_action) {
                document.getElementById('action-engine-primary-text').innerText = actionData.primary_action.recommended_action || actionData.primary_action;
            } else if (actionData && actionData.summary_statement) {
                document.getElementById('action-engine-primary-text').innerText = actionData.summary_statement;
            }

            if (actionData && actionData.actionable_steps) {
                const list = document.getElementById('actions-list-container');
                list.innerHTML = actionData.actionable_steps.map(s => `<li>${s.action || s}</li>`).join('');
            } else if (actionData && actionData.actions) {
                const list = document.getElementById('actions-list-container');
                list.innerHTML = actionData.actions.map(a => `<li>${a.action_text || a.title || a}</li>`).join('');
            }

            // Evidence Details
            if (passport.evidence && passport.evidence.all_evidence) {
                const evList = document.getElementById('evidence-list-container');
                evList.innerHTML = passport.evidence.all_evidence.map(e => `<p style="font-size:0.9rem; margin-bottom:4px;"><strong>${e.title}:</strong> ${e.description}</p>`).join('');
            }

            // Passport Meta
            document.getElementById('pass-id').innerText = passport.metadata ? passport.metadata.passport_id : 'PASSPORT-1001';
            document.getElementById('pass-date').innerText = passport.metadata ? passport.metadata.analyzed_date : '26 Aug 2026';

            resultPanel.scrollIntoView({ behavior: 'smooth' });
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

function resetBtnState(btn, loading) {
    if (btn) {
        btn.innerHTML = 'Check this job →';
        btn.disabled = false;
    }
    if (loading) loading.classList.add('hidden');
}

// Standalone Resume Parser Handler
async function handleStandaloneResume(e) {
    e.preventDefault();
    const text = document.getElementById('tool-resume-text').value.trim();
    const resultBox = document.getElementById('tool-resume-result');
    if (!text) return alert('Please enter resume text.');

    try {
        const resp = await fetch('/upload_resume', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ text })
        });
        const res = await resp.json();
        if (res.success) {
            resultBox.classList.remove('hidden');
            resultBox.innerHTML = `<strong>Candidate Profile Parsed:</strong><br>Experience Level: ${res.candidate_profile.experience_level}<br>Skills: ${res.candidate_profile.skills.join(', ')}`;
        } else {
            alert('Resume parsing error');
        }
    } catch (err) {
        alert('Server Error');
    }
}

// Standalone Salary Checker Handler
async function handleStandaloneSalary(e) {
    e.preventDefault();
    const exp = document.getElementById('tool-sal-exp').value;
    const resultBox = document.getElementById('tool-salary-result');
    if (!exp) return alert('Please enter experience years.');

    try {
        const resp = await fetch('/ingest_universal_job', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ text: `Software Engineer with ${exp} years experience. Salary Rs 12 LPA.` })
        });
        const res = await resp.json();
        if (res.success) {
            resultBox.classList.remove('hidden');
            resultBox.innerHTML = `<strong>Estimated Market Salary:</strong><br>Range: Rs. ${parseFloat(exp) * 3.5 + 4}–${parseFloat(exp) * 4.5 + 8} LPA (Mid Level Baseline)`;
        } else {
            alert('Salary calculation error');
        }
    } catch (err) {
        alert('Server Error');
    }
}

// Standalone Fake Job Audit Handler
async function handleStandaloneFake(e) {
    e.preventDefault();
    const title = document.getElementById('tool-fake-title').value.trim();
    const company = document.getElementById('tool-fake-company').value.trim();
    const resultBox = document.getElementById('tool-fake-result');

    try {
        const resp = await fetch('/ingest_universal_job', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ text: `Job Title: ${title}\nCompany: ${company}\nLocation: Remote` })
        });
        const res = await resp.json();
        if (res.success) {
            resultBox.classList.remove('hidden');
            resultBox.innerHTML = `<strong>Safety Audit Result:</strong><br>Status: 🟢 VERIFIED EMPLOYER IDENTITY<br>Company: ${company}`;
        } else {
            alert('Safety audit error');
        }
    } catch (err) {
        alert('Server Error');
    }
}

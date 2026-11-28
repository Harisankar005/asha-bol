/**
 * ASHA Bol - Frontend Application Controller
 * Handles Consent, Voice Recording, Extraction, Review & Confirmation
 */

document.addEventListener('DOMContentLoaded', () => {
  // Elements: Header & Status
  const serviceBadge = document.getElementById('service-badge');
  const networkBadge = document.getElementById('network-badge');
  const speechEngineLabel = document.getElementById('speech-engine-label');
  const extractionEngineLabel = document.getElementById('extraction-engine-label');
  const offlineAlert = document.getElementById('offline-alert');
  const permissionAlert = document.getElementById('permission-alert');
  const browserWarning = document.getElementById('browser-warning');
  const toastMessage = document.getElementById('toast-message');

  // Elements: Navigation
  const tabs = document.querySelectorAll('.nav-tab');
  const tabPanes = document.querySelectorAll('.tab-pane');
  const visitsCount = document.getElementById('visits-count');
  const flaggedCount = document.getElementById('flagged-count');

  // Elements: Consent Step
  const consentScreen = document.getElementById('consent-screen');
  const recordingScreen = document.getElementById('recording-screen');
  const consentCheckbox = document.getElementById('consent-checkbox');
  const acceptConsentBtn = document.getElementById('accept-consent-btn');
  const resetConsentBtn = document.getElementById('reset-consent-btn');

  // Elements: Recording Step
  const languageSelect = document.getElementById('language-select');
  const micBtn = document.getElementById('mic-btn');
  const micStatusLabel = document.getElementById('mic-status-label');
  const transcriptInput = document.getElementById('transcript-input');
  const clearBtn = document.getElementById('clear-btn');
  const parseBtn = document.getElementById('parse-btn');
  const sampleButtons = document.querySelectorAll('.btn-chip');

  // Elements: Review & Confirm Step
  const reviewCard = document.getElementById('review-card');
  const parserTypeBadge = document.getElementById('parser-type-badge');
  const privacyBadge = document.getElementById('privacy-badge');
  const fallbackNotice = document.getElementById('fallback-notice');
  const plausibilityBanner = document.getElementById('plausibility-banner');
  const plausibilityList = document.getElementById('plausibility-list');
  const dangerBanner = document.getElementById('danger-banner');
  const dangerList = document.getElementById('danger-list');
  const cancelReviewBtn = document.getElementById('cancel-review-btn');
  const confirmSaveBtn = document.getElementById('confirm-save-btn');

  // Form Fields
  const fieldName = document.getElementById('field-name');
  const fieldType = document.getElementById('field-type');
  const fieldVisitType = document.getElementById('field-visit-type');
  const fieldPregnancyMonths = document.getElementById('field-pregnancy-months');
  const fieldBpSystolic = document.getElementById('field-bp-systolic');
  const fieldBpDiastolic = document.getElementById('field-bp-diastolic');
  const fieldHemoglobin = document.getElementById('field-hemoglobin');
  const fieldNextVisit = document.getElementById('field-next-visit');
  const fieldSymptoms = document.getElementById('field-symptoms');
  const fieldActions = document.getElementById('field-actions');
  const fieldRawTranscript = document.getElementById('field-raw-transcript');

  // Elements: Visits List & Flagged
  const visitsTbody = document.getElementById('visits-tbody');
  const refreshVisitsBtn = document.getElementById('refresh-visits-btn');
  const flaggedCardsContainer = document.getElementById('flagged-cards-container');
  const flaggedBadgeCount = document.getElementById('flagged-badge-count');
  const seedBox = document.getElementById('seed-box');
  const seedDataBtn = document.getElementById('seed-data-btn');

  // App State
  let speechAdapter = null;
  let serverHealth = null;
  let consentGiven = false;
  let currentExtractedData = null;
  let currentIdempotencyKey = null;

  // -------------------------------------------------------------
  // Date Helpers (Asia/Kolkata & DD/MM/YYYY en-IN formatting)
  // -------------------------------------------------------------
  function getTodayLocalStr() {
    if (serverHealth && serverHealth.today_local) {
      return serverHealth.today_local;
    }
    const tz = (serverHealth && serverHealth.app_timezone) || 'Asia/Kolkata';
    return new Intl.DateTimeFormat('en-CA', { timeZone: tz }).format(new Date());
  }

  function formatDateIN(dateStr) {
    if (!dateStr) return '—';
    const pureDateMatch = /^(\d{4})-(\d{2})-(\d{2})$/.exec(String(dateStr).trim());
    if (pureDateMatch) {
      return `${pureDateMatch[3]}/${pureDateMatch[2]}/${pureDateMatch[1]}`;
    }
    const dt = new Date(dateStr);
    if (isNaN(dt.getTime())) return dateStr;
    const tz = (serverHealth && serverHealth.app_timezone) || 'Asia/Kolkata';
    return new Intl.DateTimeFormat('en-IN', {
      timeZone: tz,
      day: '2-digit',
      month: '2-digit',
      year: 'numeric'
    }).format(dt);
  }

  function formatDateTimeIN(dateStr) {
    if (!dateStr) return '—';
    const dt = new Date(dateStr);
    if (isNaN(dt.getTime())) return dateStr;
    const tz = (serverHealth && serverHealth.app_timezone) || 'Asia/Kolkata';
    return new Intl.DateTimeFormat('en-IN', {
      timeZone: tz,
      day: '2-digit',
      month: '2-digit',
      year: 'numeric',
      hour: '2-digit',
      minute: '2-digit'
    }).format(dt);
  }

  // -------------------------------------------------------------
  // 1. Toast Notifications
  // -------------------------------------------------------------
  function showToast(message, type = 'success') {
    toastMessage.textContent = message;
    toastMessage.className = `toast toast-${type}`;
    toastMessage.classList.remove('hidden');
    setTimeout(() => {
      toastMessage.classList.add('hidden');
    }, 4000);
  }

  // -------------------------------------------------------------
  // 2. Health & Services Capabilities Check
  // -------------------------------------------------------------
  async function checkHealth() {
    try {
      const res = await fetch('/api/health');
      if (!res.ok) throw new Error('Health check failed');
      const data = await res.json();
      serverHealth = data;

      if (data.services.gemini_configured) {
        serviceBadge.className = 'badge badge-success';
        serviceBadge.textContent = `Gemini AI (${data.services.gemini_model || 'gemini-2.5-flash'})`;
        extractionEngineLabel.textContent = `Google Gemini (${data.services.gemini_model || 'gemini-2.5-flash'}) with JSON Schema`;
      } else {
        serviceBadge.className = 'badge badge-warning';
        serviceBadge.textContent = 'Gemini key not set, using basic parser';
        extractionEngineLabel.textContent = 'Deterministic Rule-Based Parser (Fallback)';
      }

      // Show Load Synthetic Sample Data card ONLY when DEMO_MODE=true
      if (seedBox) {
        if (data.demo_mode) {
          seedBox.classList.remove('hidden');
        } else {
          seedBox.classList.add('hidden');
        }
      }
    } catch (err) {
      console.warn('Backend connection error:', err);
      serviceBadge.className = 'badge badge-danger';
      serviceBadge.textContent = 'Server Offline';
      extractionEngineLabel.textContent = 'Offline';
    }
  }

  // -------------------------------------------------------------
  // 3. Network Connectivity State
  // -------------------------------------------------------------
  function updateNetworkStatus() {
    if (navigator.onLine) {
      networkBadge.className = 'badge badge-success';
      networkBadge.textContent = 'Online';
      offlineAlert.classList.add('hidden');
    } else {
      networkBadge.className = 'badge badge-warning';
      networkBadge.textContent = 'Offline';
      offlineAlert.classList.remove('hidden');
    }
  }
  window.addEventListener('online', updateNetworkStatus);
  window.addEventListener('offline', updateNetworkStatus);

  // -------------------------------------------------------------
  // 4. Tab Navigation
  // -------------------------------------------------------------
  tabs.forEach(tab => {
    tab.addEventListener('click', () => {
      const targetTabId = tab.getAttribute('data-tab');
      tabs.forEach(t => t.classList.remove('active'));
      tabPanes.forEach(p => p.classList.remove('active'));

      tab.classList.add('active');
      const targetPane = document.getElementById(targetTabId);
      if (targetPane) targetPane.classList.add('active');

      if (targetTabId === 'visits-tab' || targetTabId === 'flagged-tab') {
        loadVisits();
      }
    });
  });

  // -------------------------------------------------------------
  // 5. Consent Step Logic (Always unchecked on every page load)
  // -------------------------------------------------------------
  function resetConsentState() {
    consentGiven = false;
    consentCheckbox.checked = false;
    acceptConsentBtn.disabled = true;
    recordingScreen.classList.add('hidden');
    reviewCard.classList.add('hidden');
    consentScreen.classList.remove('hidden');
  }

  // Enforce unchecked state on initial load and browser back/forward cache restore
  resetConsentState();
  window.addEventListener('pageshow', resetConsentState);

  consentCheckbox.addEventListener('change', () => {
    acceptConsentBtn.disabled = !consentCheckbox.checked;
  });

  acceptConsentBtn.addEventListener('click', () => {
    if (!consentCheckbox.checked) return;
    consentGiven = true;
    consentScreen.classList.add('hidden');
    recordingScreen.classList.remove('hidden');
    showToast('Beneficiary verbal consent verified and recorded.');
  });

  resetConsentBtn.addEventListener('click', resetConsentState);

  // -------------------------------------------------------------
  // 6. Speech Recognition Setup (Web Speech API)
  // -------------------------------------------------------------
  if (!SpeechRecognitionAdapter.isSupported()) {
    browserWarning.classList.remove('hidden');
    micStatusLabel.textContent = 'Mic not supported (Use Chrome/Edge or text box)';
    micBtn.disabled = true;
    micBtn.style.opacity = '0.6';
    micBtn.style.cursor = 'not-allowed';
    speechEngineLabel.textContent = 'Not supported in this browser (Chrome/Edge required)';
  } else {
    speechAdapter = new SpeechRecognitionAdapter({
      language: languageSelect.value,
      onStart: () => {
        micBtn.classList.add('recording');
        micStatusLabel.textContent = 'Listening... Speak your visit note';
        permissionAlert.classList.add('hidden');
      },
      onEnd: () => {
        micBtn.classList.remove('recording');
        micStatusLabel.textContent = 'Click to Start Speaking';
      },
      onResult: ({ full }) => {
        transcriptInput.value = full;
      },
      onError: (err) => {
        micBtn.classList.remove('recording');
        micStatusLabel.textContent = 'Click to Retry';
        if (err === 'not-allowed' || err === 'permission-denied') {
          permissionAlert.classList.remove('hidden');
        } else if (err !== 'no-speech') {
          console.warn('Speech recognition warning/error:', err);
        }
      }
    });

    languageSelect.addEventListener('change', () => {
      if (speechAdapter) {
        speechAdapter.setLanguage(languageSelect.value);
      }
    });

    micBtn.addEventListener('click', () => {
      if (!speechAdapter) return;
      if (speechAdapter.isListening) {
        speechAdapter.stop();
      } else {
        speechAdapter.setTranscript(transcriptInput.value);
        speechAdapter.start();
      }
    });
  }

  // -------------------------------------------------------------
  // 7. Quick Test Utterance Chips
  // -------------------------------------------------------------
  sampleButtons.forEach(btn => {
    btn.addEventListener('click', () => {
      const sampleText = btn.getAttribute('data-sample');
      const sampleLang = btn.getAttribute('data-lang');
      if (sampleLang && languageSelect) {
        languageSelect.value = sampleLang;
        if (speechAdapter) speechAdapter.setLanguage(sampleLang);
      }
      transcriptInput.value = sampleText;
      if (speechAdapter) speechAdapter.setTranscript(sampleText);
    });
  });

  clearBtn.addEventListener('click', () => {
    transcriptInput.value = '';
    if (speechAdapter) speechAdapter.resetTranscript();
    reviewCard.classList.add('hidden');
  });

  // -------------------------------------------------------------
  // 8. Extraction Step (POST /api/extract)
  // -------------------------------------------------------------
  parseBtn.addEventListener('click', async () => {
    const text = transcriptInput.value.trim();
    if (!text) {
      alert('Please speak or type a visit note before extracting.');
      return;
    }

    if (speechAdapter && speechAdapter.isListening) {
      speechAdapter.stop();
    }

    parseBtn.disabled = true;
    parseBtn.innerHTML = '<span>⏳ Extracting & Checking Danger Signs...</span>';

    try {
      const res = await fetch('/api/extract', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          transcript: text,
          language: languageSelect.value
        })
      });

      if (!res.ok) {
        const errData = await res.json();
        throw new Error(errData.detail || 'Extraction failed');
      }

      const result = await res.json();
      currentExtractedData = result;
      populateReviewForm(result);
      reviewCard.classList.remove('hidden');
      reviewCard.scrollIntoView({ behavior: 'smooth' });
    } catch (err) {
      alert(`Error during extraction: ${err.message}`);
    } finally {
      parseBtn.disabled = false;
      parseBtn.innerHTML = '<span>⚡ Extract & Check Danger Signs</span>';
    }
  });

  function populateReviewForm(result) {
    const ext = result.extracted;
    fieldName.value = ext.beneficiary_name || '';
    fieldType.value = ext.beneficiary_type || 'other';
    fieldVisitType.value = ext.visit_type || '';
    fieldPregnancyMonths.value = ext.pregnancy_months || '';
    fieldBpSystolic.value = ext.bp_systolic || '';
    fieldBpDiastolic.value = ext.bp_diastolic || '';
    fieldHemoglobin.value = ext.hemoglobin || '';
    fieldNextVisit.value = ext.next_visit_date || '';
    fieldSymptoms.value = (ext.symptoms || []).join(', ');
    fieldActions.value = (ext.actions_taken || []).join(', ');
    fieldRawTranscript.textContent = ext.raw_transcript || transcriptInput.value;

    // Parser engine badge
    if (result.engine === 'gemini') {
      parserTypeBadge.className = 'badge badge-success';
      parserTypeBadge.textContent = 'Engine: Google Gemini (Structured)';
      privacyBadge.classList.remove('hidden');
    } else {
      parserTypeBadge.className = 'badge badge-warning';
      parserTypeBadge.textContent = 'Engine: Deterministic Fallback';
      privacyBadge.classList.add('hidden');
    }

    // Generate unique idempotency key per review session to prevent double-submit duplicates
    currentIdempotencyKey = (window.crypto && window.crypto.randomUUID)
      ? window.crypto.randomUUID()
      : `${Date.now()}-${Math.random().toString(36).slice(2)}`;

    // Fallback Notice (if Gemini failed/timed out)
    if (fallbackNotice) {
      if (result.fallback_notice) {
        fallbackNotice.textContent = `ℹ️ ${result.fallback_notice}`;
        fallbackNotice.classList.remove('hidden');
      } else {
        fallbackNotice.textContent = '';
        fallbackNotice.classList.add('hidden');
      }
    }

    // Plausibility Warnings Banner
    if (plausibilityBanner && plausibilityList) {
      plausibilityList.innerHTML = '';
      if (result.plausibility_warnings && result.plausibility_warnings.length > 0) {
        plausibilityBanner.classList.remove('hidden');
        result.plausibility_warnings.forEach(w => {
          const li = document.createElement('li');
          li.textContent = w;
          plausibilityList.appendChild(li);
        });
      } else {
        plausibilityBanner.classList.add('hidden');
      }
    }

    // Danger Signs Banner (with exact trigger aid for worker verification)
    dangerList.innerHTML = '';
    if (result.danger_details && result.danger_details.length > 0) {
      dangerBanner.classList.remove('hidden');
      result.danger_details.forEach(detail => {
        const li = document.createElement('li');
        const reasonSpan = document.createElement('span');
        reasonSpan.textContent = detail.reason + ' ';
        const triggerBadge = document.createElement('span');
        triggerBadge.className = 'badge badge-warning';
        triggerBadge.textContent = `Triggered by: ${detail.trigger}`;
        li.appendChild(reasonSpan);
        li.appendChild(triggerBadge);
        dangerList.appendChild(li);
      });
    } else if (result.danger_flags && result.danger_flags.length > 0) {
      dangerBanner.classList.remove('hidden');
      result.danger_reasons.forEach(reason => {
        const li = document.createElement('li');
        li.textContent = reason;
        dangerList.appendChild(li);
      });
    } else {
      dangerBanner.classList.add('hidden');
    }
  }

  cancelReviewBtn.addEventListener('click', () => {
    reviewCard.classList.add('hidden');
    transcriptInput.scrollIntoView({ behavior: 'smooth' });
  });

  // -------------------------------------------------------------
  // 9. Confirm & Save Step (POST /api/visits)
  // -------------------------------------------------------------
  confirmSaveBtn.addEventListener('click', async () => {
    const name = fieldName.value.trim();
    if (!name) {
      alert('Beneficiary Name is missing. Please enter the beneficiary name before confirming.');
      fieldName.focus();
      return;
    }

    if (!consentGiven) {
      alert('Verbal consent has not been confirmed. Please complete the consent step.');
      return;
    }

    // Parse symptoms & actions from comma-separated inputs
    const symptoms = fieldSymptoms.value.split(',').map(s => s.trim()).filter(Boolean);
    const actions = fieldActions.value.split(',').map(a => a.trim()).filter(Boolean);

    const visitPayload = {
      beneficiary_name: name,
      beneficiary_type: fieldType.value,
      visit_type: fieldVisitType.value.trim() || 'Routine Community Visit',
      pregnancy_months: fieldPregnancyMonths.value ? parseInt(fieldPregnancyMonths.value, 10) : null,
      bp_systolic: fieldBpSystolic.value ? parseInt(fieldBpSystolic.value, 10) : null,
      bp_diastolic: fieldBpDiastolic.value ? parseInt(fieldBpDiastolic.value, 10) : null,
      hemoglobin: fieldHemoglobin.value ? parseFloat(fieldHemoglobin.value) : null,
      symptoms: symptoms,
      actions_taken: actions,
      next_visit_date: fieldNextVisit.value || null,
      raw_transcript: transcriptInput.value.trim(),
      language: languageSelect.value,
      danger_flags: currentExtractedData ? currentExtractedData.danger_flags : [],
      danger_reasons: currentExtractedData ? currentExtractedData.danger_reasons : [],
      idempotency_key: currentIdempotencyKey,
      consent_given: true,
      confirmed: true
    };

    confirmSaveBtn.disabled = true;
    confirmSaveBtn.innerHTML = '<span>Saving...</span>';

    try {
      const res = await fetch('/api/visits', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(visitPayload)
      });

      if (!res.ok) {
        const err = await res.json();
        throw new Error(err.detail || 'Failed to save visit');
      }

      const saveRes = await res.json();
      showToast(`✅ Visit for ${name} confirmed and saved successfully!`);

      // Reset record form & transcript
      transcriptInput.value = '';
      if (speechAdapter) speechAdapter.resetTranscript();
      reviewCard.classList.add('hidden');

      // Switch to Visits list tab to show the saved record
      const visitsTabBtn = document.querySelector('.nav-tab[data-tab="visits-tab"]');
      if (visitsTabBtn) visitsTabBtn.click();
    } catch (err) {
      alert(`Save failed: ${err.message}`);
    } finally {
      confirmSaveBtn.disabled = false;
      confirmSaveBtn.innerHTML = '<span>✅ Confirm & Save Visit Record</span>';
    }
  });

  // -------------------------------------------------------------
  // 10. Load Saved Visits, Due Follow-ups & Flagged Cases
  // -------------------------------------------------------------
  const dueFollowupsCard = document.getElementById('due-followups-card');
  const dueBadgeCount = document.getElementById('due-badge-count');
  const dueListContainer = document.getElementById('due-list-container');

  async function loadVisits() {
    try {
      const res = await fetch('/api/visits');
      if (!res.ok) {
        if (res.status === 403) {
          visitsTbody.innerHTML = `<tr><td colspan="6" class="text-center">Access restricted: Admin token required or DEMO_MODE must be enabled.</td></tr>`;
          return;
        }
        throw new Error('Failed to load visits');
      }

      const visits = await res.json();
      renderVisitsTable(visits);
      renderDueFollowups(visits);
      renderFlaggedCases(visits);
    } catch (err) {
      console.warn('Could not load visits:', err);
    }
  }

  function renderDueFollowups(visits) {
    const todayStr = getTodayLocalStr();
    const dueVisits = visits.filter(v => v.next_visit_date && v.next_visit_date <= todayStr);
    
    if (!dueFollowupsCard) return;

    if (dueVisits.length === 0) {
      dueFollowupsCard.classList.add('hidden');
      return;
    }

    dueFollowupsCard.classList.remove('hidden');
    dueBadgeCount.textContent = dueVisits.length;
    dueListContainer.innerHTML = '';

    dueVisits.forEach(v => {
      const isOverdue = v.next_visit_date < todayStr;
      const tagClass = isOverdue ? 'due-tag-overdue' : 'due-tag-today';
      const tagLabel = isOverdue ? `Overdue (${formatDateIN(v.next_visit_date)})` : `Due Today (${formatDateIN(v.next_visit_date)})`;

      const item = document.createElement('div');
      item.className = 'due-item';
      item.innerHTML = `
        <div>
          <strong>${escapeHtml(v.beneficiary_name || 'Unnamed')}</strong> (${escapeHtml(v.beneficiary_type)}) 
          <span style="color: #64748b; font-size: 0.8rem;">• ${escapeHtml(v.visit_type || 'Follow-up')}</span>
        </div>
        <span class="${tagClass}">${tagLabel}</span>
      `;
      dueListContainer.appendChild(item);
    });
  }

  function renderVisitsTable(visits) {
    visitsCount.textContent = visits.length;
    if (visits.length === 0) {
      visitsTbody.innerHTML = `<tr><td colspan="6" class="text-center">No visits recorded yet. Record a visit above.</td></tr>`;
      return;
    }

    visitsTbody.innerHTML = '';
    visits.forEach((v, index) => {
      const dateStr = formatDateIN(v.created_at);
      const nextDueStr = formatDateIN(v.next_visit_date);
      const bpStr = (v.bp_systolic && v.bp_diastolic) ? `${v.bp_systolic}/${v.bp_diastolic} mmHg` : 'Not recorded';
      const hbStr = v.hemoglobin ? `${v.hemoglobin} g/dL` : 'Not recorded';
      
      const dangerIcon = v.has_danger_signs 
        ? `<span class="badge badge-danger">🚨 Danger Flag (${v.danger_flags.length})</span>`
        : `<span class="badge badge-success">Normal</span>`;

      // Main Row
      const tr = document.createElement('tr');
      tr.className = 'visit-row';
      tr.setAttribute('data-target', `detail-row-${index}`);
      tr.innerHTML = `
        <td><strong>${escapeHtml(v.beneficiary_name || 'Unnamed')}</strong></td>
        <td><span class="badge badge-info">${escapeHtml(v.beneficiary_type)}</span></td>
        <td>${dateStr}</td>
        <td>${dangerIcon}</td>
        <td>${nextDueStr}</td>
        <td><button type="button" class="expand-btn"><span>Expand</span> ▼</button></td>
      `;

      // Expandable Detail Row
      const detailTr = document.createElement('tr');
      detailTr.id = `detail-row-${index}`;
      detailTr.className = 'visit-details-row hidden';
      
      let dangerReasonsHtml = '';
      if (v.danger_reasons && v.danger_reasons.length > 0) {
        dangerReasonsHtml = `
          <div class="danger-banner" style="margin: 0.5rem 0;">
            <strong>🚨 Triggered Danger Sign Explanations:</strong>
            <ul style="margin: 0.35rem 0 0 1rem;">
              ${v.danger_reasons.map(r => `<li>${escapeHtml(r)}</li>`).join('')}
            </ul>
          </div>
        `;
      }

      detailTr.innerHTML = `
        <td colspan="6">
          <div class="details-grid">
            <div class="details-box">
              <strong>Vitals & Health Metrics</strong>
              <p>Blood Pressure: <strong>${bpStr}</strong></p>
              <p>Hemoglobin: <strong>${hbStr}</strong></p>
              ${v.pregnancy_months ? `<p>Gestational Age: <strong>${v.pregnancy_months} Months</strong></p>` : ''}
              <p>Visit Type: <em>${escapeHtml(v.visit_type || 'Routine Community Visit')}</em></p>
            </div>
            <div class="details-box">
              <strong>Symptoms & Interventions</strong>
              <p>Symptoms: ${(v.symptoms || []).join(', ') || 'None reported'}</p>
              <p>Actions Taken: ${(v.actions_taken || []).join(', ') || 'None reported'}</p>
              <p>Spoken Language: <code>${escapeHtml(v.language || 'hi-IN')}</code></p>
              <p>Consent: <span class="badge badge-success">Verbal Consent Obtained</span></p>
            </div>
          </div>
          ${dangerReasonsHtml}
          <div class="raw-transcript-view" style="margin-top: 0.75rem;">
            <strong>Original Spoken Transcript:</strong> "${escapeHtml(v.raw_transcript)}"
          </div>
        </td>
      `;

      // Toggle row expansion on click
      tr.addEventListener('click', () => {
        const isHidden = detailTr.classList.contains('hidden');
        detailTr.classList.toggle('hidden');
        const btnSpan = tr.querySelector('.expand-btn span');
        if (btnSpan) btnSpan.textContent = isHidden ? 'Collapse' : 'Expand';
      });

      visitsTbody.appendChild(tr);
      visitsTbody.appendChild(detailTr);
    });
  }

  function renderFlaggedCases(visits) {
    // Newest first
    const flagged = visits.filter(v => v.has_danger_signs);
    flaggedCount.textContent = flagged.length;
    flaggedBadgeCount.textContent = `${flagged.length} Cases Flagged`;

    if (flagged.length === 0) {
      flaggedCardsContainer.innerHTML = `<div class="empty-state">No danger signs flagged so far. All beneficiaries stable.</div>`;
      return;
    }

    flaggedCardsContainer.innerHTML = '';
    flagged.forEach(f => {
      const card = document.createElement('div');
      card.className = 'flagged-card';
      const reasonsHtml = (f.danger_reasons || []).map(r => `<li>${escapeHtml(r)}</li>`).join('');
      const nextDueFormatted = f.next_visit_date ? formatDateIN(f.next_visit_date) : 'Immediate';
      const recordedFormatted = formatDateTimeIN(f.created_at);
      
      card.innerHTML = `
        <div class="section-header">
          <h3>Beneficiary: <strong>${escapeHtml(f.beneficiary_name || 'Unnamed')}</strong> (${escapeHtml(f.beneficiary_type)})</h3>
          <span class="badge badge-danger">🚨 URGENT MO / PHC REFERRAL</span>
        </div>
        <p><strong>Vitals:</strong> BP: ${f.bp_systolic || '—'}/${f.bp_diastolic || '—'} mmHg | Hb: ${f.hemoglobin ? f.hemoglobin + ' g/dL' : '—'}</p>
        <p><strong>Symptoms:</strong> ${(f.symptoms || []).join(', ') || 'None reported'}</p>
        <div class="danger-banner" style="margin: 0.5rem 0;">
          <strong>Triggered Clinical Danger Signs:</strong>
          <ul style="margin: 0.35rem 0 0 1rem;">${reasonsHtml}</ul>
        </div>
        <p style="margin-top: 0.5rem;"><small><strong>Next Due:</strong> ${nextDueFormatted} | <strong>Recorded:</strong> ${recordedFormatted}</small></p>
        <div class="raw-transcript-view" style="margin-top: 0.5rem;">
          <small><strong>Note:</strong> "${escapeHtml(f.raw_transcript)}"</small>
        </div>
      `;
      flaggedCardsContainer.appendChild(card);
    });
  }

  // Seed Synthetic Demo Data Button (Idempotent, only visible in DEMO_MODE=true)
  if (seedDataBtn) {
    seedDataBtn.addEventListener('click', async () => {
      seedDataBtn.disabled = true;
      seedDataBtn.textContent = 'Loading Sample Data...';
      try {
        const res = await fetch('/api/seed', { method: 'POST' });
        if (!res.ok) throw new Error('Seeding failed');
        const data = await res.json();
        if (data.records_seeded > 0) {
          showToast(`Loaded ${data.records_seeded} synthetic demo visits successfully!`);
        } else {
          showToast('Demo sample records already exist (no duplicates added).');
        }
        await loadVisits();
      } catch (err) {
        alert(`Seeding error: ${err.message}`);
      } finally {
        seedDataBtn.disabled = false;
        seedDataBtn.textContent = 'Load Synthetic Sample Data';
      }
    });
  }

  if (refreshVisitsBtn) refreshVisitsBtn.addEventListener('click', loadVisits);

  // Helper escape HTML
  function escapeHtml(str) {
    if (!str) return '';
    return str.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  }

  // Initial runs
  updateNetworkStatus();
  checkHealth().then(() => loadVisits());
});

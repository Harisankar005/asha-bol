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
  const offlineAlertText = document.getElementById('offline-alert-text');
  const permissionAlert = document.getElementById('permission-alert');
  const speechErrorAlert = document.getElementById('speech-error-alert');
  const actionErrorAlert = document.getElementById('action-error-alert');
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
  const offlineVoiceBox = document.getElementById('offline-voice-box');
  const offlineVoiceToggle = document.getElementById('offline-voice-toggle');
  const offlineVoiceStatus = document.getElementById('offline-voice-status');
  const cancelPackInstallBtn = document.getElementById('cancel-pack-install-btn');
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
  const fieldNameError = document.getElementById('field-name-error');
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

  // Elements: Visits List, Pagination & Flagged
  const visitsTbody = document.getElementById('visits-tbody');
  const refreshVisitsBtn = document.getElementById('refresh-visits-btn');
  const flaggedCardsContainer = document.getElementById('flagged-cards-container');
  const flaggedBadgeCount = document.getElementById('flagged-badge-count');
  const flaggedPagination = document.getElementById('flagged-pagination');
  const prevFlaggedPageBtn = document.getElementById('prev-flagged-page-btn');
  const nextFlaggedPageBtn = document.getElementById('next-flagged-page-btn');
  const flaggedPageInfoLabel = document.getElementById('flagged-page-info-label');
  const seedBox = document.getElementById('seed-box');
  const seedDataBtn = document.getElementById('seed-data-btn');
  const dueFollowupsCard = document.getElementById('due-followups-card');
  const dueBadgeCount = document.getElementById('due-badge-count');
  const dueListContainer = document.getElementById('due-list-container');
  const visitsPagination = document.getElementById('visits-pagination');
  const prevPageBtn = document.getElementById('prev-page-btn');
  const nextPageBtn = document.getElementById('next-page-btn');
  const pageInfoLabel = document.getElementById('page-info-label');

  // App State
  const PAGE_SIZE = 50;
  let allVisitsCache = [];
  let flaggedVisitsCache = [];
  let currentPage = 1;
  let currentFlaggedPage = 1;
  let speechAdapter = null;
  let serverHealth = null;
  let consentGiven = false;
  let currentExtractedData = null;
  let currentIdempotencyKey = null;

  const OFFLINE_VOICE_NOTICE = "You're offline. Voice needs internet. You can still type the visit note below. Extraction, review and saving work offline.";
  const ONLINE_RESTORED_NOTICE = "Back online. Voice is available again.";
  const SPEECH_NETWORK_ERROR = "The speech service could not be reached. Try again, or type your note below.";
  const SERVER_UNREACHABLE_ERROR = "Cannot reach the server. Your note is still in the box. Try again when you're connected.";

  let wasOffline = (typeof navigator !== 'undefined' && navigator.onLine === false);
  let onlineNoticeTimer = null;
  let onDeviceState = 'unsupported';
  let installAttemptId = 0;

  // -------------------------------------------------------------
  // DOM & Date Helpers (XSS-safe DOM builders + Asia/Kolkata DD/MM/YYYY)
  // -------------------------------------------------------------
  function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined && text !== null) node.textContent = String(text);
    return node;
  }

  function createChevronIcon() {
    if (!document.createElementNS) return document.createTextNode('');
    const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
    svg.setAttribute('viewBox', '0 0 24 24');
    svg.setAttribute('width', '14');
    svg.setAttribute('height', '14');
    svg.setAttribute('fill', 'none');
    svg.setAttribute('stroke', 'currentColor');
    svg.setAttribute('stroke-width', '1.75');
    svg.setAttribute('stroke-linecap', 'round');
    svg.setAttribute('stroke-linejoin', 'round');
    svg.setAttribute('aria-hidden', 'true');
    svg.setAttribute('class', 'ui-icon chevron-icon');
    const poly = document.createElementNS('http://www.w3.org/2000/svg', 'polyline');
    poly.setAttribute('points', '6 9 12 15 18 9');
    svg.appendChild(poly);
    return svg;
  }

  function showActionError(msg) {
    if (!actionErrorAlert) return;
    if (!msg) {
      actionErrorAlert.textContent = '';
      actionErrorAlert.classList.add('hidden');
      return;
    }
    actionErrorAlert.textContent = msg;
    actionErrorAlert.classList.remove('hidden');
  }

  function showSpeechError(msg) {
    if (!speechErrorAlert) return;
    if (!msg) {
      speechErrorAlert.textContent = '';
      speechErrorAlert.classList.add('hidden');
      return;
    }
    speechErrorAlert.textContent = msg;
    speechErrorAlert.classList.remove('hidden');
  }

  function getTodayLocalStr() {
    if (serverHealth && serverHealth.today_local) {
      return serverHealth.today_local;
    }
    const tz = (serverHealth && serverHealth.app_timezone) || 'Asia/Kolkata';
    return new Intl.DateTimeFormat('en-CA', { timeZone: tz }).format(new Date());
  }

  function formatDateIN(dateStr) {
    if (!dateStr) return '—';
    const tz = (serverHealth && serverHealth.app_timezone) || 'Asia/Kolkata';
    const pureDateMatch = /^(\d{4})-(\d{2})-(\d{2})$/.exec(String(dateStr).trim());
    const dt = pureDateMatch
      ? new Date(Date.UTC(Number(pureDateMatch[1]), Number(pureDateMatch[2]) - 1, Number(pureDateMatch[3]), 6, 30, 0))
      : new Date(dateStr);
    if (isNaN(dt.getTime())) return dateStr;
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
    if (typeof navigator !== 'undefined' && navigator.onLine === false) {
      serviceBadge.className = 'badge badge-warning';
      serviceBadge.textContent = 'Offline mode (cached UI)';
      return;
    }
    try {
      const res = await fetch('/api/health');
      if (!res.ok) throw new Error('Health check failed');
      const data = await res.json();
      serverHealth = data;

      if (data.status === 'degraded') {
        serviceBadge.className = 'badge badge-danger';
        serviceBadge.textContent = 'Storage Degraded';
      } else if (data.services.gemini_configured) {
        serviceBadge.className = 'badge badge-success';
        serviceBadge.textContent = `Gemini AI (${data.services.gemini_model || 'gemini-2.5-flash'})`;
        extractionEngineLabel.textContent = `Google Gemini (${data.services.gemini_model || 'gemini-2.5-flash'}) with JSON Schema`;
      } else {
        serviceBadge.className = 'badge badge-warning';
        serviceBadge.textContent = 'Gemini key not set, using basic parser';
        extractionEngineLabel.textContent = 'Deterministic Rule-Based Parser (Fallback)';
      }

      if (seedBox) {
        if (data.demo_mode) {
          seedBox.classList.remove('hidden');
        } else {
          seedBox.classList.add('hidden');
        }
      }
    } catch (_) {
      serviceBadge.className = 'badge badge-danger';
      serviceBadge.textContent = 'Server Offline';
      extractionEngineLabel.textContent = 'Offline';
    }
  }

  // -------------------------------------------------------------
  // 3. Network Connectivity & Mic Availability State
  // -------------------------------------------------------------
  function isOfflineVoiceReady() {
    return Boolean(offlineVoiceToggle && offlineVoiceToggle.checked && onDeviceState === 'available');
  }

  function showOfflineNotice(message) {
    if (offlineAlertText) {
      offlineAlertText.textContent = message;
    } else if (offlineAlert) {
      offlineAlert.textContent = message;
    }
    if (offlineAlert) {
      offlineAlert.classList.remove('hidden');
    }
  }

  function syncMicAvailability(moveFocusOnBlock = false) {
    if (!SpeechRecognitionAdapter.isSupported()) {
      micBtn.disabled = true;
      micBtn.classList.add('mic-disabled');
      micBtn.setAttribute('aria-label', 'Voice recognition not supported in this browser');
      micBtn.setAttribute('title', 'Speech recognition requires Chrome or Edge. Type your note below.');
      micStatusLabel.textContent = 'Mic not supported (Use Chrome/Edge or text box)';
      return;
    }

    const isOffline = (typeof navigator !== 'undefined' && navigator.onLine === false);
    if (isOffline && !isOfflineVoiceReady()) {
      if (speechAdapter && (speechAdapter.isListening || speechAdapter.isStarting)) {
        speechAdapter.stop();
      }
      micBtn.classList.remove('recording');
      micBtn.disabled = true;
      micBtn.classList.add('mic-disabled');
      micBtn.setAttribute('aria-label', 'Microphone unavailable offline. Type your visit note below.');
      micBtn.setAttribute('title', "You're offline. Voice needs internet. Type the visit note below.");
      micStatusLabel.textContent = 'Voice unavailable offline';
      if (moveFocusOnBlock && transcriptInput && recordingScreen && !recordingScreen.classList.contains('hidden')) {
        transcriptInput.focus();
      }
      return;
    }

    micBtn.disabled = false;
    micBtn.classList.remove('mic-disabled');
    micBtn.setAttribute('aria-label', 'Start or stop voice dictation');
    micBtn.setAttribute('title', 'Start or stop voice dictation');
    if (!speechAdapter || (!speechAdapter.isListening && !speechAdapter.isStarting)) {
      micStatusLabel.textContent = isOfflineVoiceReady() ? 'Start speaking (offline voice)' : 'Start speaking';
    }
  }

  function updateNetworkStatus(isInitial = false) {
    const isOnline = (typeof navigator === 'undefined') ? true : (navigator.onLine !== false);

    if (isOnline) {
      networkBadge.className = 'badge badge-success';
      networkBadge.textContent = 'Online';
      showActionError(null);
      if (!isInitial && wasOffline) {
        wasOffline = false;
        if (onlineNoticeTimer) clearTimeout(onlineNoticeTimer);
        showOfflineNotice(ONLINE_RESTORED_NOTICE);
        onlineNoticeTimer = setTimeout(() => {
          if (offlineAlert) offlineAlert.classList.add('hidden');
          onlineNoticeTimer = null;
        }, 3000);
      } else {
        wasOffline = false;
        if (!onlineNoticeTimer && offlineAlert) {
          offlineAlert.classList.add('hidden');
        }
      }
      syncMicAvailability(false);
      if (!isInitial) {
        checkHealth();
      }
    } else {
      if (onlineNoticeTimer) {
        clearTimeout(onlineNoticeTimer);
        onlineNoticeTimer = null;
      }
      wasOffline = true;
      networkBadge.className = 'badge badge-warning';
      networkBadge.textContent = 'Offline';
      showOfflineNotice(OFFLINE_VOICE_NOTICE);
      syncMicAvailability(!isInitial);
    }
  }
  window.addEventListener('online', () => updateNetworkStatus(false));
  window.addEventListener('offline', () => updateNetworkStatus(false));

  // -------------------------------------------------------------
  // 4. Tab Navigation (URL-synced + Keyboard Arrow Support)
  // -------------------------------------------------------------
  function activateTab(targetTabId, syncUrl = true) {
    tabs.forEach(t => {
      const isMatch = t.getAttribute('data-tab') === targetTabId;
      t.classList.toggle('active', isMatch);
      t.setAttribute('aria-selected', isMatch ? 'true' : 'false');
    });
    tabPanes.forEach(p => {
      p.classList.toggle('active', p.id === targetTabId);
    });

    if (syncUrl && window.location && window.history && window.history.replaceState) {
      const url = new URL(window.location.href);
      if (targetTabId === 'record-tab') {
        url.searchParams.delete('tab');
      } else {
        url.searchParams.set('tab', targetTabId);
      }
      window.history.replaceState({}, '', url);
    }

    showActionError(null);
    if (targetTabId === 'visits-tab' || targetTabId === 'flagged-tab') {
      loadVisits(true);
    }
  }

  tabs.forEach((tab, index) => {
    tab.addEventListener('click', () => {
      activateTab(tab.getAttribute('data-tab'));
    });

    tab.addEventListener('keydown', (e) => {
      if (e.key === 'ArrowRight' || e.key === 'ArrowLeft') {
        e.preventDefault();
        const delta = e.key === 'ArrowRight' ? 1 : -1;
        const nextIdx = (index + delta + tabs.length) % tabs.length;
        tabs[nextIdx].focus();
        activateTab(tabs[nextIdx].getAttribute('data-tab'));
      }
    });
  });

  const initialTab = (window.location && window.location.search)
    ? new URLSearchParams(window.location.search).get('tab')
    : null;
  if (initialTab && document.getElementById(initialTab)) {
    activateTab(initialTab, false);
  }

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
  // 6. Speech Recognition Setup (Web Speech API + Optional On-Device)
  // -------------------------------------------------------------
  async function refreshOnDeviceAvailability() {
    if (!offlineVoiceBox || !offlineVoiceToggle || !offlineVoiceStatus || !cancelPackInstallBtn) return;
    if (!SpeechRecognitionAdapter.isSupported() || !SpeechRecognitionAdapter.isOnDeviceSupported()) {
      onDeviceState = 'unsupported';
      offlineVoiceBox.classList.add('hidden');
      return;
    }

    offlineVoiceBox.classList.remove('hidden');
    const lang = languageSelect.value;
    const status = await SpeechRecognitionAdapter.checkOnDeviceAvailability(lang);
    onDeviceState = status;
    cancelPackInstallBtn.classList.add('hidden');

    if (status === 'available') {
      offlineVoiceToggle.disabled = false;
      const enabled = Boolean(offlineVoiceToggle.checked);
      if (speechAdapter) speechAdapter.setProcessLocally(enabled);
      offlineVoiceStatus.textContent = enabled
        ? `Offline voice enabled for ${lang}.`
        : `Offline voice available for ${lang} (turn on to use without internet).`;
    } else if (status === 'downloadable') {
      offlineVoiceToggle.disabled = false;
      offlineVoiceToggle.checked = false;
      if (speechAdapter) speechAdapter.setProcessLocally(false);
      offlineVoiceStatus.textContent = `Offline voice pack for ${lang} needs download.`;
    } else if (status === 'downloading') {
      offlineVoiceToggle.disabled = true;
      offlineVoiceStatus.textContent = `Downloading offline voice pack for ${lang}…`;
      cancelPackInstallBtn.classList.remove('hidden');
    } else {
      offlineVoiceToggle.checked = false;
      offlineVoiceToggle.disabled = true;
      if (speechAdapter) speechAdapter.setProcessLocally(false);
      offlineVoiceStatus.textContent = `Offline voice unavailable for ${lang}. You can type your visit note below.`;
    }
    syncMicAvailability(false);
  }

  if (!SpeechRecognitionAdapter.isSupported()) {
    browserWarning.classList.remove('hidden');
    micStatusLabel.textContent = 'Mic not supported (Use Chrome/Edge or text box)';
    micBtn.disabled = true;
    micBtn.classList.add('mic-disabled');
    speechEngineLabel.textContent = 'Not supported in this browser (Chrome/Edge required)';
  } else {
    speechAdapter = new SpeechRecognitionAdapter({
      language: languageSelect.value,
      onStart: () => {
        micBtn.classList.add('recording');
        micStatusLabel.textContent = isOfflineVoiceReady()
          ? 'Recording offline… Speak your visit note'
          : 'Recording… Speak your visit note';
        permissionAlert.classList.add('hidden');
        showSpeechError(null);
      },
      onEnd: () => {
        micBtn.classList.remove('recording');
        syncMicAvailability(false);
      },
      onResult: ({ full }) => {
        transcriptInput.value = full;
      },
      onError: (err) => {
        micBtn.classList.remove('recording');
        if (err === 'offline') {
          showSpeechError(null);
          showOfflineNotice(OFFLINE_VOICE_NOTICE);
          syncMicAvailability(true);
          return;
        }
        micStatusLabel.textContent = 'Tap to retry';
        if (err === 'not-allowed' || err === 'permission-denied') {
          permissionAlert.classList.remove('hidden');
          showSpeechError(null);
        } else if (err === 'no-speech') {
          showSpeechError('No speech detected. Check your microphone and speak clearly, or type in the text box below.');
        } else if (err === 'aborted') {
          showSpeechError('Voice recording stopped.');
        } else if (err === 'network') {
          if (typeof navigator !== 'undefined' && navigator.onLine === false && !isOfflineVoiceReady()) {
            showSpeechError(null);
            showOfflineNotice(OFFLINE_VOICE_NOTICE);
            syncMicAvailability(true);
          } else {
            showSpeechError(SPEECH_NETWORK_ERROR);
          }
        } else if (err === 'language-not-supported') {
          showSpeechError(`Selected language (${languageSelect.value}) is not supported by this browser speech engine. Please type your note directly below.`);
        } else {
          showSpeechError(`Voice input error (${err}). You can type or edit your note in the text box below.`);
        }
      }
    });

    languageSelect.addEventListener('change', () => {
      showSpeechError(null);
      installAttemptId += 1;
      if (speechAdapter) {
        speechAdapter.setLanguage(languageSelect.value);
      }
      refreshOnDeviceAvailability();
    });

    if (offlineVoiceToggle && cancelPackInstallBtn) {
      offlineVoiceToggle.addEventListener('change', async () => {
        const lang = languageSelect.value;
        if (!offlineVoiceToggle.checked) {
          installAttemptId += 1;
          if (speechAdapter) speechAdapter.setProcessLocally(false);
          cancelPackInstallBtn.classList.add('hidden');
          if (onDeviceState === 'available') {
            offlineVoiceStatus.textContent = `Offline voice available for ${lang} (turn on to use without internet).`;
          }
          syncMicAvailability(false);
          return;
        }

        const status = await SpeechRecognitionAdapter.checkOnDeviceAvailability(lang);
        onDeviceState = status;

        if (status === 'available') {
          if (speechAdapter) speechAdapter.setProcessLocally(true);
          offlineVoiceStatus.textContent = `Offline voice enabled for ${lang}.`;
          syncMicAvailability(false);
        } else if (status === 'downloadable' || status === 'downloading') {
          const myAttempt = ++installAttemptId;
          onDeviceState = 'downloading';
          offlineVoiceToggle.disabled = true;
          cancelPackInstallBtn.classList.remove('hidden');
          offlineVoiceStatus.textContent = `Downloading offline voice pack for ${lang}…`;

          const installRes = await SpeechRecognitionAdapter.installOnDevicePack(lang);
          if (myAttempt !== installAttemptId) return;

          cancelPackInstallBtn.classList.add('hidden');
          offlineVoiceToggle.disabled = false;

          if (installRes.ok) {
            const verified = await SpeechRecognitionAdapter.checkOnDeviceAvailability(lang);
            if (myAttempt !== installAttemptId) return;
            if (verified === 'available' || verified === 'downloadable') {
              // Note: some mocks return 'available' after install()
              onDeviceState = 'available';
              offlineVoiceToggle.checked = true;
              if (speechAdapter) speechAdapter.setProcessLocally(true);
              offlineVoiceStatus.textContent = `Offline voice enabled for ${lang}.`;
            } else {
              onDeviceState = verified;
              offlineVoiceToggle.checked = false;
              if (speechAdapter) speechAdapter.setProcessLocally(false);
              offlineVoiceStatus.textContent = `Offline voice unavailable for ${lang}. You can type your visit note below.`;
            }
          } else {
            onDeviceState = 'downloadable';
            offlineVoiceToggle.checked = false;
            if (speechAdapter) speechAdapter.setProcessLocally(false);
            offlineVoiceStatus.textContent = `Offline voice pack download failed for ${lang}. You can still type your visit note below.`;
          }
          syncMicAvailability(false);
        } else {
          offlineVoiceToggle.checked = false;
          offlineVoiceToggle.disabled = true;
          if (speechAdapter) speechAdapter.setProcessLocally(false);
          offlineVoiceStatus.textContent = `Offline voice unavailable for ${lang}. You can type your visit note below.`;
          syncMicAvailability(false);
        }
      });

      cancelPackInstallBtn.addEventListener('click', () => {
        installAttemptId += 1;
        onDeviceState = 'downloadable';
        offlineVoiceToggle.checked = false;
        offlineVoiceToggle.disabled = false;
        if (speechAdapter) speechAdapter.setProcessLocally(false);
        cancelPackInstallBtn.classList.add('hidden');
        offlineVoiceStatus.textContent = 'Offline voice download cancelled. You can type your note below.';
        syncMicAvailability(false);
      });
    }

    micBtn.addEventListener('click', () => {
      if (!speechAdapter) return;
      if (navigator.onLine === false && !isOfflineVoiceReady()) {
        showSpeechError(null);
        showOfflineNotice(OFFLINE_VOICE_NOTICE);
        syncMicAvailability(true);
        return;
      }
      if (speechAdapter.isListening || speechAdapter.isStarting) {
        speechAdapter.stop();
        micBtn.classList.remove('recording');
        syncMicAvailability(false);
      } else {
        showSpeechError(null);
        permissionAlert.classList.add('hidden');
        speechAdapter.setProcessLocally(isOfflineVoiceReady());
        speechAdapter.setTranscript(transcriptInput.value);
        speechAdapter.start();
      }
    });

    refreshOnDeviceAvailability();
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
        refreshOnDeviceAvailability();
      }
      transcriptInput.value = sampleText;
      if (speechAdapter) speechAdapter.setTranscript(sampleText);
      showActionError(null);
    });
  });

  clearBtn.addEventListener('click', () => {
    transcriptInput.value = '';
    if (speechAdapter) speechAdapter.resetTranscript();
    reviewCard.classList.add('hidden');
    showActionError(null);
    showSpeechError(null);
  });

  // -------------------------------------------------------------
  // 8. Extraction Step (POST /api/extract)
  // -------------------------------------------------------------
  parseBtn.addEventListener('click', async () => {
    showActionError(null);
    const text = transcriptInput.value.trim();
    if (!text) {
      showActionError('Please speak or type a visit note before extracting.');
      transcriptInput.focus();
      return;
    }

    if (speechAdapter && (speechAdapter.isListening || speechAdapter.isStarting)) {
      speechAdapter.stop();
    }

    parseBtn.disabled = true;
    parseBtn.textContent = 'Extracting & checking danger signs…';

    try {
      let res;
      try {
        res = await fetch('/api/extract', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            transcript: text,
            language: languageSelect.value
          })
        });
      } catch (_) {
        showActionError(SERVER_UNREACHABLE_ERROR);
        return;
      }

      if (!res.ok) {
        const errData = await res.json().catch(() => ({}));
        throw new Error(errData.detail || 'Extraction failed');
      }

      const result = await res.json();
      currentExtractedData = result;
      populateReviewForm(result);
      reviewCard.classList.remove('hidden');
      reviewCard.scrollIntoView({ behavior: 'smooth' });
    } catch (err) {
      showActionError(`Extraction failed: ${err.message}. Your note is still in the box.`);
    } finally {
      parseBtn.disabled = false;
      parseBtn.textContent = 'Extract & check danger signs';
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

    if (result.engine === 'gemini') {
      parserTypeBadge.className = 'badge badge-success';
      parserTypeBadge.textContent = 'Engine: Google Gemini (Structured)';
      privacyBadge.classList.remove('hidden');
    } else {
      parserTypeBadge.className = 'badge badge-warning';
      parserTypeBadge.textContent = 'Engine: Deterministic Fallback';
      privacyBadge.classList.add('hidden');
    }

    currentIdempotencyKey = (window.crypto && window.crypto.randomUUID)
      ? window.crypto.randomUUID()
      : `${Date.now()}-${Math.random().toString(36).slice(2)}`;

    if (fallbackNotice) {
      if (result.fallback_notice) {
        fallbackNotice.textContent = result.fallback_notice;
        fallbackNotice.classList.remove('hidden');
      } else {
        fallbackNotice.textContent = '';
        fallbackNotice.classList.add('hidden');
      }
    }

    if (plausibilityBanner && plausibilityList) {
      plausibilityList.textContent = '';
      if (result.plausibility_warnings && result.plausibility_warnings.length > 0) {
        plausibilityBanner.classList.remove('hidden');
        result.plausibility_warnings.forEach(w => {
          plausibilityList.appendChild(el('li', null, w));
        });
      } else {
        plausibilityBanner.classList.add('hidden');
      }
    }

    dangerList.textContent = '';
    if (result.danger_details && result.danger_details.length > 0) {
      dangerBanner.classList.remove('hidden');
      result.danger_details.forEach(detail => {
        const li = document.createElement('li');
        li.appendChild(el('span', null, `${detail.reason} `));
        li.appendChild(el('span', 'badge badge-mono', `Triggered by: ${detail.trigger}`));
        dangerList.appendChild(li);
      });
    } else if (result.danger_flags && result.danger_flags.length > 0) {
      dangerBanner.classList.remove('hidden');
      result.danger_reasons.forEach(reason => {
        dangerList.appendChild(el('li', null, reason));
      });
    } else {
      dangerBanner.classList.add('hidden');
    }
  }

  cancelReviewBtn.addEventListener('click', () => {
    reviewCard.classList.add('hidden');
    showActionError(null);
    transcriptInput.scrollIntoView({ behavior: 'smooth' });
  });

  function clearFieldNameError() {
    if (fieldNameError) {
      fieldNameError.textContent = '';
      fieldNameError.classList.add('hidden');
    }
    if (fieldName) {
      fieldName.removeAttribute('aria-invalid');
      fieldName.removeAttribute('aria-describedby');
    }
  }

  if (fieldName) {
    fieldName.addEventListener('input', clearFieldNameError);
  }

  // Warn user before accidental close when unconfirmed review or typed draft exists
  window.addEventListener('beforeunload', (e) => {
    const hasReviewOpen = reviewCard && !reviewCard.classList.contains('hidden');
    const hasDraftText = transcriptInput && transcriptInput.value.trim().length > 0;
    if (hasReviewOpen || hasDraftText) {
      e.preventDefault();
      e.returnValue = '';
    }
  });

  // -------------------------------------------------------------
  // 9. Confirm & Save Step (POST /api/visits)
  // -------------------------------------------------------------
  confirmSaveBtn.addEventListener('click', async () => {
    showActionError(null);
    clearFieldNameError();
    const name = fieldName.value.trim();
    if (!name) {
      if (fieldNameError) {
        fieldNameError.textContent = 'Beneficiary Name is required before saving.';
        fieldNameError.classList.remove('hidden');
        fieldName.setAttribute('aria-invalid', 'true');
        fieldName.setAttribute('aria-describedby', 'field-name-error');
      }
      showActionError('Beneficiary Name is missing. Please enter the beneficiary name before confirming.');
      fieldName.focus();
      return;
    }

    if (!consentGiven) {
      showActionError('Verbal consent has not been confirmed. Please complete Step 1 consent.');
      return;
    }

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
    confirmSaveBtn.textContent = 'Saving…';

    try {
      let res;
      try {
        res = await fetch('/api/visits', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(visitPayload)
        });
      } catch (_) {
        showActionError(SERVER_UNREACHABLE_ERROR);
        return;
      }

      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.detail || 'Failed to save visit');
      }

      const saveRes = await res.json();
      if (saveRes.status === 'duplicate_ignored') {
        showToast(`Visit for ${name} was already saved.`);
      } else {
        showToast(`Visit for ${name} confirmed and saved.`);
      }

      transcriptInput.value = '';
      if (speechAdapter) speechAdapter.resetTranscript();
      reviewCard.classList.add('hidden');

      const visitsTabBtn = document.querySelector('.nav-tab[data-tab="visits-tab"]');
      if (visitsTabBtn) visitsTabBtn.click();
    } catch (err) {
      showActionError(`Save failed: ${err.message}`);
    } finally {
      confirmSaveBtn.disabled = false;
      confirmSaveBtn.textContent = 'Confirm & save visit';
    }
  });

  // -------------------------------------------------------------
  // 10. Load Saved Visits, Due Follow-ups & Flagged Cases (XSS-Safe DOM)
  // -------------------------------------------------------------
  let visitsLoadSeq = 0;
  async function loadVisits(allowWhileOffline = false) {
    if (!allowWhileOffline && typeof navigator !== 'undefined' && navigator.onLine === false) {
      return;
    }
    const seq = ++visitsLoadSeq;
    try {
      const res = await fetch('/api/visits');
      if (seq !== visitsLoadSeq) return;
      if (!res.ok) {
        if (res.status === 403) {
          visitsTbody.textContent = '';
          const tr = document.createElement('tr');
          const td = el('td', 'text-center', 'Access restricted: Admin token required or DEMO_MODE must be enabled.');
          td.colSpan = 6;
          tr.appendChild(td);
          visitsTbody.appendChild(tr);
          if (visitsPagination) visitsPagination.classList.add('hidden');
          return;
        }
        throw new Error('Failed to load visits');
      }

      const data = await res.json();
      if (seq !== visitsLoadSeq) return;
      allVisitsCache = data;
      currentPage = 1;
      renderVisitsPage();
      renderDueFollowups(allVisitsCache);
      renderFlaggedCases(allVisitsCache);
    } catch (_) {
      // Quietly avoid console noise when offline or during transient reload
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
    dueListContainer.textContent = '';

    dueVisits.forEach(v => {
      const isOverdue = v.next_visit_date < todayStr;
      const tagClass = isOverdue ? 'due-tag-overdue' : 'due-tag-today';
      const tagLabel = isOverdue ? `Overdue (${formatDateIN(v.next_visit_date)})` : `Due Today (${formatDateIN(v.next_visit_date)})`;

      const item = el('div', 'due-item');
      const left = document.createElement('div');
      left.appendChild(el('strong', null, v.beneficiary_name || 'Unnamed'));
      left.appendChild(document.createTextNode(` (${v.beneficiary_type}) `));
      const meta = el('span', 'due-meta', `• ${v.visit_type || 'Follow-up'}`);
      left.appendChild(meta);

      item.appendChild(left);
      item.appendChild(el('span', tagClass, tagLabel));
      dueListContainer.appendChild(item);
    });
  }

  function renderVisitsPage() {
    const total = allVisitsCache.length;
    visitsCount.textContent = total;
    visitsTbody.textContent = '';

    if (total === 0) {
      const tr = document.createElement('tr');
      const td = el('td', 'text-center', 'No visits recorded yet. Record a visit above.');
      td.colSpan = 6;
      tr.appendChild(td);
      visitsTbody.appendChild(tr);
      if (visitsPagination) visitsPagination.classList.add('hidden');
      return;
    }

    const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE));
    if (currentPage > totalPages) currentPage = totalPages;
    const startIdx = (currentPage - 1) * PAGE_SIZE;
    const pageVisits = allVisitsCache.slice(startIdx, startIdx + PAGE_SIZE);

    if (visitsPagination) {
      if (total > PAGE_SIZE) {
        visitsPagination.classList.remove('hidden');
        pageInfoLabel.textContent = `Showing ${startIdx + 1}–${Math.min(startIdx + PAGE_SIZE, total)} of ${total} (Page ${currentPage}/${totalPages})`;
        prevPageBtn.disabled = currentPage <= 1;
        nextPageBtn.disabled = currentPage >= totalPages;
      } else {
        visitsPagination.classList.add('hidden');
      }
    }

    pageVisits.forEach((v, idx) => {
      const dateStr = formatDateIN(v.created_at);
      const nextDueStr = formatDateIN(v.next_visit_date);
      const bpStr = (v.bp_systolic && v.bp_diastolic) ? `${v.bp_systolic}/${v.bp_diastolic} mmHg` : 'Not recorded';
      const hbStr = v.hemoglobin ? `${v.hemoglobin} g/dL` : 'Not recorded';

      const tr = el('tr', 'visit-row');
      const tdName = document.createElement('td');
      tdName.appendChild(el('strong', null, v.beneficiary_name || 'Unnamed'));

      const tdType = document.createElement('td');
      tdType.appendChild(el('span', 'badge badge-info', v.beneficiary_type));

      const tdDate = el('td', null, dateStr);

      const tdDanger = document.createElement('td');
      if (v.has_danger_signs) {
        tdDanger.appendChild(el('span', 'badge badge-danger', `Danger flag (${v.danger_flags.length})`));
      } else {
        tdDanger.appendChild(el('span', 'status-normal-text', 'Normal'));
      }

      const tdNext = el('td', null, nextDueStr);

      const tdAction = document.createElement('td');
      const detailRowId = `detail-row-${startIdx + idx}`;
      const expandBtn = el('button', 'expand-btn');
      expandBtn.type = 'button';
      expandBtn.setAttribute('aria-expanded', 'false');
      expandBtn.setAttribute('aria-controls', detailRowId);
      const expandText = el('span', null, 'Expand');
      expandBtn.appendChild(expandText);
      expandBtn.appendChild(createChevronIcon());
      tdAction.appendChild(expandBtn);

      tr.append(tdName, tdType, tdDate, tdDanger, tdNext, tdAction);

      // Expandable Detail Row (100% textContent, zero untrusted HTML interpolation)
      const detailTr = el('tr', 'visit-details-row hidden');
      detailTr.id = detailRowId;
      const detailTd = document.createElement('td');
      detailTd.colSpan = 6;

      const grid = el('div', 'details-grid');

      const box1 = el('div', 'details-box');
      box1.appendChild(el('strong', null, 'Vitals & Health Metrics'));
      const pBp = document.createElement('p');
      pBp.appendChild(document.createTextNode('Blood Pressure: '));
      pBp.appendChild(el('strong', null, bpStr));
      const pHb = document.createElement('p');
      pHb.appendChild(document.createTextNode('Hemoglobin: '));
      pHb.appendChild(el('strong', null, hbStr));
      box1.append(pBp, pHb);
      if (v.pregnancy_months) {
        const pPm = document.createElement('p');
        pPm.appendChild(document.createTextNode('Gestational Age: '));
        pPm.appendChild(el('strong', null, `${v.pregnancy_months} Months`));
        box1.appendChild(pPm);
      }
      const pVt = document.createElement('p');
      pVt.appendChild(document.createTextNode('Visit Type: '));
      pVt.appendChild(el('span', null, v.visit_type || 'Routine Community Visit'));
      box1.appendChild(pVt);

      const box2 = el('div', 'details-box');
      box2.appendChild(el('strong', null, 'Symptoms & Interventions'));
      box2.appendChild(el('p', null, `Symptoms: ${(v.symptoms || []).join(', ') || 'None reported'}`));
      box2.appendChild(el('p', null, `Actions Taken: ${(v.actions_taken || []).join(', ') || 'None reported'}`));
      const pLang = document.createElement('p');
      pLang.appendChild(document.createTextNode('Spoken Language: '));
      pLang.appendChild(el('code', null, v.language || 'hi-IN'));
      const pCons = document.createElement('p');
      pCons.appendChild(document.createTextNode('Consent: '));
      pCons.appendChild(el('span', 'badge badge-success', 'Verbal consent obtained'));
      box2.append(pLang, pCons);

      grid.append(box1, box2);
      detailTd.appendChild(grid);

      if (v.danger_reasons && v.danger_reasons.length > 0) {
        const dBox = el('div', 'danger-banner compact-banner');
        dBox.appendChild(el('strong', null, 'Triggered danger sign reasons'));
        const ul = el('ul', 'compact-list');
        v.danger_reasons.forEach(r => ul.appendChild(el('li', null, r)));
        dBox.appendChild(ul);
        detailTd.appendChild(dBox);
      }

      const rawBox = el('div', 'raw-transcript-view mt-md');
      rawBox.appendChild(el('strong', null, 'Original Spoken Transcript: '));
      rawBox.appendChild(document.createTextNode(`“${v.raw_transcript || ''}”`));
      detailTd.appendChild(rawBox);

      detailTr.appendChild(detailTd);

      const toggleDetailRow = () => {
        const isHidden = detailTr.classList.contains('hidden');
        detailTr.classList.toggle('hidden');
        expandText.textContent = isHidden ? 'Collapse' : 'Expand';
        expandBtn.setAttribute('aria-expanded', isHidden ? 'true' : 'false');
      };

      tr.addEventListener('click', (e) => {
        if (e.target.closest('button')) return;
        toggleDetailRow();
      });
      expandBtn.addEventListener('click', toggleDetailRow);

      visitsTbody.appendChild(tr);
      visitsTbody.appendChild(detailTr);
    });
  }

  if (prevPageBtn) {
    prevPageBtn.addEventListener('click', () => {
      if (currentPage > 1) {
        currentPage -= 1;
        renderVisitsPage();
      }
    });
  }
  if (nextPageBtn) {
    nextPageBtn.addEventListener('click', () => {
      const totalPages = Math.max(1, Math.ceil(allVisitsCache.length / PAGE_SIZE));
      if (currentPage < totalPages) {
        currentPage += 1;
        renderVisitsPage();
      }
    });
  }

  function renderFlaggedCases(visits) {
    flaggedVisitsCache = visits.filter(v => v.has_danger_signs);
    currentFlaggedPage = 1;
    flaggedCount.textContent = flaggedVisitsCache.length;
    flaggedBadgeCount.textContent = `${flaggedVisitsCache.length} Cases Flagged`;
    renderFlaggedPage();
  }

  function renderFlaggedPage() {
    flaggedCardsContainer.textContent = '';
    const total = flaggedVisitsCache.length;

    if (total === 0) {
      flaggedCardsContainer.appendChild(el('div', 'empty-state', 'No danger signs flagged so far. All beneficiaries stable.'));
      if (flaggedPagination) flaggedPagination.classList.add('hidden');
      return;
    }

    const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE));
    if (currentFlaggedPage > totalPages) currentFlaggedPage = totalPages;
    const startIdx = (currentFlaggedPage - 1) * PAGE_SIZE;
    const pageFlagged = flaggedVisitsCache.slice(startIdx, startIdx + PAGE_SIZE);

    if (flaggedPagination) {
      if (total > PAGE_SIZE) {
        flaggedPagination.classList.remove('hidden');
        flaggedPageInfoLabel.textContent = `Showing ${startIdx + 1}–${Math.min(startIdx + PAGE_SIZE, total)} of ${total} (Page ${currentFlaggedPage}/${totalPages})`;
        prevFlaggedPageBtn.disabled = currentFlaggedPage <= 1;
        nextFlaggedPageBtn.disabled = currentFlaggedPage >= totalPages;
      } else {
        flaggedPagination.classList.add('hidden');
      }
    }

    pageFlagged.forEach(f => {
      const card = el('div', 'flagged-card');
      const header = el('div', 'section-header');
      const h3 = document.createElement('h3');
      h3.appendChild(el('strong', null, f.beneficiary_name || 'Unnamed'));
      h3.appendChild(document.createTextNode(` · ${f.beneficiary_type}`));
      header.appendChild(h3);
      header.appendChild(el('span', 'badge badge-danger', 'Urgent PHC referral'));
      card.appendChild(header);

      const pVitals = document.createElement('p');
      pVitals.appendChild(el('strong', null, 'Vitals: '));
      pVitals.appendChild(document.createTextNode(
        `BP: ${f.bp_systolic || '—'}/${f.bp_diastolic || '—'} mmHg | Hb: ${f.hemoglobin ? `${f.hemoglobin} g/dL` : 'Not recorded'}`
      ));
      card.appendChild(pVitals);

      const pSymp = document.createElement('p');
      pSymp.appendChild(el('strong', null, 'Symptoms: '));
      pSymp.appendChild(document.createTextNode((f.symptoms || []).join(', ') || 'None reported'));
      card.appendChild(pSymp);

      const dBanner = el('div', 'danger-banner compact-banner');
      dBanner.appendChild(el('strong', null, 'Triggered Clinical Danger Signs:'));
      const ul = el('ul', 'compact-list');
      (f.danger_reasons || []).forEach(r => ul.appendChild(el('li', null, r)));
      dBanner.appendChild(ul);
      card.appendChild(dBanner);

      const nextDueFormatted = f.next_visit_date ? formatDateIN(f.next_visit_date) : 'Immediate';
      const recordedFormatted = formatDateTimeIN(f.created_at);
      const pMeta = el('p', 'mt-sm');
      const smallMeta = document.createElement('small');
      smallMeta.appendChild(el('strong', null, 'Next Due: '));
      smallMeta.appendChild(document.createTextNode(`${nextDueFormatted} | `));
      smallMeta.appendChild(el('strong', null, 'Recorded: '));
      smallMeta.appendChild(document.createTextNode(recordedFormatted));
      pMeta.appendChild(smallMeta);
      card.appendChild(pMeta);

      const rawDiv = el('div', 'raw-transcript-view mt-sm');
      const smallRaw = document.createElement('small');
      smallRaw.appendChild(el('strong', null, 'Note: '));
      smallRaw.appendChild(document.createTextNode(`“${f.raw_transcript || ''}”`));
      rawDiv.appendChild(smallRaw);
      card.appendChild(rawDiv);

      flaggedCardsContainer.appendChild(card);
    });
  }

  if (prevFlaggedPageBtn) {
    prevFlaggedPageBtn.addEventListener('click', () => {
      if (currentFlaggedPage > 1) {
        currentFlaggedPage -= 1;
        renderFlaggedPage();
      }
    });
  }
  if (nextFlaggedPageBtn) {
    nextFlaggedPageBtn.addEventListener('click', () => {
      const totalPages = Math.max(1, Math.ceil(flaggedVisitsCache.length / PAGE_SIZE));
      if (currentFlaggedPage < totalPages) {
        currentFlaggedPage += 1;
        renderFlaggedPage();
      }
    });
  }

  if (seedDataBtn) {
    seedDataBtn.addEventListener('click', async () => {
      seedDataBtn.disabled = true;
      seedDataBtn.textContent = 'Loading sample visits…';
      try {
        const res = await fetch('/api/seed', { method: 'POST' });
        if (!res.ok) throw new Error('Seeding failed');
        const data = await res.json();
        if (data.records_seeded > 0) {
          showToast(`Loaded ${data.records_seeded} synthetic sample visits.`);
        } else {
          showToast('Sample visits already present (no duplicates added).');
        }
        await loadVisits();
      } catch (err) {
        showActionError(`Seeding error: ${err.message}`);
      } finally {
        seedDataBtn.disabled = false;
        seedDataBtn.textContent = 'Load sample visits';
      }
    });
  }

  if (refreshVisitsBtn) refreshVisitsBtn.addEventListener('click', loadVisits);

  // Register offline app-shell Service Worker after load so initial startup stays fast
  if (
    typeof navigator !== 'undefined'
    && 'serviceWorker' in navigator
    && window.location
    && window.location.protocol !== 'file:'
  ) {
    window.addEventListener('load', () => {
      navigator.serviceWorker.register('/sw.js', { scope: '/' }).catch(() => {});
    });
  }

  // Initial runs
  updateNetworkStatus(true);
  checkHealth().then(() => loadVisits());
});

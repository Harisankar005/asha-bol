/**
 * ASHA Bol - Speech-to-Text Adapter
 * 
 * Default implementation wraps Browser Web Speech API (SpeechRecognition).
 * Modular interface allows swapping with other speech providers in future.
 */

class SpeechRecognitionAdapter {
  constructor(options = {}) {
    this.options = {
      language: options.language || 'hi-IN',
      continuous: options.continuous !== false,
      interimResults: options.interimResults !== false,
      onResult: options.onResult || (() => {}),
      onError: options.onError || (() => {}),
      onStart: options.onStart || (() => {}),
      onEnd: options.onEnd || (() => {}),
    };

    this.recognition = null;
    this.isListening = false;
    this.finalTranscript = '';
    this.lastFinalChunk = '';
    this.lastFinalTimestamp = 0;
    this.init();
  }

  /**
   * Evaluates whether a duplicate final chunk from mobile WebSpeech should be dropped.
   * Drops only if it exactly equals the previous final chunk and arrives within 1 second.
   */
  static shouldDropChunk(newChunk, prevChunk, newTimestamp, prevTimestamp) {
    if (!newChunk || !prevChunk) return false;
    const isExactMatch = (newChunk.trim() === prevChunk.trim());
    const isWithinOneSecond = (newTimestamp - prevTimestamp < 1000);
    return isExactMatch && isWithinOneSecond;
  }

  /**
   * Check if the browser supports Speech Recognition
   */
  static isSupported() {
    return 'SpeechRecognition' in window || 'webkitSpeechRecognition' in window;
  }

  /**
   * Initialize speech recognition instance
   */
  init() {
    if (!SpeechRecognitionAdapter.isSupported()) {
      console.warn('SpeechRecognition API is not supported in this browser environment.');
      return;
    }

    const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
    this.recognition = new SpeechRecognition();
    this.recognition.continuous = this.options.continuous;
    this.recognition.interimResults = this.options.interimResults;
    this.recognition.lang = this.options.language;

    this.recognition.onstart = () => {
      this.isListening = true;
      this.options.onStart();
    };

    this.recognition.onresult = (event) => {
      let interimTranscript = '';
      const now = Date.now();
      for (let i = event.resultIndex; i < event.results.length; ++i) {
        const transcript = event.results[i][0].transcript;
        if (event.results[i].isFinal) {
          const trimmed = transcript.trim();
          
          // Drop duplicate chunk if exactly equal to previous and arrived within 1000ms
          if (SpeechRecognitionAdapter.shouldDropChunk(trimmed, this.lastFinalChunk, now, this.lastFinalTimestamp)) {
            continue;
          }

          this.lastFinalChunk = trimmed;
          this.lastFinalTimestamp = now;
          this.finalTranscript += (this.finalTranscript ? ' ' : '') + trimmed;
        } else {
          interimTranscript += transcript;
        }
      }

      this.options.onResult({
        final: this.finalTranscript,
        interim: interimTranscript,
        full: (this.finalTranscript + ' ' + interimTranscript).trim()
      });
    };

    this.recognition.onerror = (event) => {
      console.error('Speech recognition error:', event.error);
      this.options.onError(event.error);
    };

    this.recognition.onend = () => {
      this.isListening = false;
      this.options.onEnd();
    };
  }

  /**
   * Set spoken language code (e.g. 'hi-IN', 'ta-IN', 'ml-IN', 'en-IN')
   */
  setLanguage(langCode) {
    this.options.language = langCode;
    if (this.recognition) {
      this.recognition.lang = langCode;
    }
  }

  /**
   * Start recording / listening
   */
  start() {
    if (!this.recognition) {
      this.init();
    }
    if (!this.recognition) {
      this.options.onError('not_supported');
      return;
    }
    if (this.isListening) return;

    try {
      this.recognition.start();
    } catch (e) {
      console.error('Failed to start recognition:', e);
      this.options.onError(e.message);
    }
  }

  /**
   * Stop recording / listening
   */
  stop() {
    if (!this.recognition || !this.isListening) return;
    try {
      this.recognition.stop();
    } catch (e) {
      console.error('Failed to stop recognition:', e);
    }
  }

  /**
   * Reset internal transcript buffer
   */
  resetTranscript() {
    this.finalTranscript = '';
  }

  /**
   * Set existing transcript (e.g. when user edits or loads sample)
   */
  setTranscript(text) {
    this.finalTranscript = text || '';
  }
}

// Export to window
window.SpeechRecognitionAdapter = SpeechRecognitionAdapter;

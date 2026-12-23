// Voice: the interviewer reading questions aloud, and the candidate's spoken answer.

const Voice = (() => {
    const synth = window.speechSynthesis;
    // Names of common voices, because browsers don't say whether a voice sounds male or female.
    const FEMALE = /female|heera|neerja|kalpana|swara|veena|isha|zira|jenny|aria|samantha|victoria|karen|moira|tessa|hazel|susan|sonia|libby/i;
    const MALE = /\bmale\b|ravi|prabhat|rishi|hemant|madhur|david|mark|guy|daniel|george|ryan|james|alex|fred|thomas/i;
    let current = null;     // the speech in progress; also keeps the utterance from being garbage collected
    let muted = false;
    try { muted = sessionStorage.getItem('interview-muted') === '1'; } catch (error) { /* storage is blocked */ }

    const supported = () => Boolean(synth && window.SpeechSynthesisUtterance);

    function loadVoices() {
        const voices = synth.getVoices();
        if (voices.length) return Promise.resolve(voices);
        return new Promise(resolve => {
            const done = () => { clearTimeout(wait); synth.onvoiceschanged = null; resolve(synth.getVoices()); };
            const wait = setTimeout(done, 1000);
            synth.onvoiceschanged = done;
        });
    }

    function pickVoice(voices, interviewer) {
        const [wanted, other] = interviewer === 'aarav' ? [MALE, FEMALE] : [FEMALE, MALE];
        const isFit = voice => wanted.test(voice.name) && !(wanted === MALE && FEMALE.test(voice.name));
        const english = voices.filter(voice => /^en\b/i.test(voice.lang.replace('_', '-')));
        const indian = english.filter(voice => /^en[-_]IN/i.test(voice.lang));
        return indian.find(isFit) || indian.find(voice => !other.test(voice.name)) || english.find(isFit)
            || english.find(voice => !other.test(voice.name)) || indian[0] || english[0] || null;
    }

    // Speaks `text`. onDone(reason) is called exactly once: 'ended', 'stopped', 'blocked' or 'failed'.
    function speak(text, interviewer, { onStart, onWord, onDone }) {
        stop();
        const speech = { utterance: null, paused: false };
        speech.finish = reason => {
            if (speech.finished) return;
            speech.finished = true;
            if (current === speech) current = null;
            onDone(reason);
        };
        current = speech;
        if (muted || !supported()) { speech.finish('stopped'); return; }
        loadVoices().then(voices => {
            if (speech.finished) return;
            const utterance = new SpeechSynthesisUtterance(text);
            const voice = pickVoice(voices, interviewer);
            if (voice) utterance.voice = voice;
            utterance.lang = voice ? voice.lang : 'en-IN';
            utterance.onstart = () => { if (!speech.finished) onStart(); };
            utterance.onboundary = () => { if (!speech.finished) onWord(); };
            utterance.onend = () => speech.finish('ended');
            utterance.onerror = event => speech.finish(event.error === 'not-allowed' ? 'blocked' : 'failed');
            speech.utterance = utterance;
            synth.speak(utterance);
        }).catch(() => speech.finish('failed'));
    }

    function stop() {
        const speech = current;
        if (supported()) { synth.resume(); synth.cancel(); }
        if (speech) speech.finish('stopped');
    }

    // Returns true when now paused.
    function togglePause() {
        if (!current) return false;
        current.paused = !current.paused;
        if (current.paused) synth.pause(); else synth.resume();
        return current.paused;
    }

    function setMuted(value) {
        muted = value;
        try { sessionStorage.setItem('interview-muted', value ? '1' : '0'); } catch (error) { /* storage is blocked */ }
        if (value) stop();
    }

    return { speak, stop, togglePause, setMuted, supported, isMuted: () => muted };
})();


// Records the spoken answer and turns it into text while the candidate talks. Finished phrases are
// added to the end of the text box, so nothing the candidate typed or corrected is overwritten.
// When the browser can't do that, the recording itself is kept and the server transcribes it.
const Dictation = (() => {
    const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
    const FATAL = ['not-allowed', 'service-not-allowed', 'audio-capture', 'network', 'language-not-supported'];
    let session = null;     // the recording in progress
    let starting = null;
    let kept = null;        // { blob, name }: a recording without a usable transcript

    const isRecording = () => Boolean(session);
    const recording = () => kept;
    const discard = () => { kept = null; };

    function listen(own, handlers) {
        const recognition = new Recognition();
        own.recognition = recognition;
        recognition.continuous = true;
        recognition.interimResults = true;
        recognition.lang = 'en-IN';
        let handled = 0;        // results already added to the text
        recognition.onresult = event => {
            if (own.cancelled) return;
            own.pending = '';
            for (let i = handled; i < event.results.length; i++) {
                const text = event.results[i][0].transcript.trim();
                if (event.results[i].isFinal) {
                    handled = i + 1;
                    if (text) { own.heard = true; handlers.onText(text); }
                } else {
                    own.pending += `${text} `;
                }
            }
            handlers.onInterim(own.pending.trim());
        };
        recognition.onerror = event => {
            if (!FATAL.includes(event.error)) return;
            own.failed = true;
            if (!own.stopping && handlers.onNoText) handlers.onNoText();
        };
        recognition.onend = () => {
            const rest = own.pending.trim();
            own.pending = '';
            if (rest && !own.cancelled) { own.heard = true; handlers.onText(rest); }
            if (!own.cancelled) handlers.onInterim('');
            // Browsers stop listening after a pause, so start again while the candidate is still answering.
            if (!own.stopping && !own.failed) setTimeout(() => (own.stopping ? own.recognitionDone() : listen(own, handlers)), 250);
            else own.recognitionDone();
        };
        try {
            recognition.start();
        } catch (error) {
            own.failed = true;
            own.recognitionDone();
        }
    }

    // Resolves to '' when recording started, or to a message for the candidate. With `record: false`
    // (the microphone check) it listens and shows words, but no audio is kept.
    async function start(handlers, { record = true } = {}) {
        if (session || starting) return '';
        const attempt = { cancelled: false };
        starting = attempt;
        let stream;
        try {
            if (record && !window.MediaRecorder) throw new DOMException('', 'NotSupportedError');
            stream = await Devices.open('microphone');
        } catch (error) {
            if (starting === attempt) starting = null;
            if (attempt.cancelled) return '';
            return Devices.explain(error, 'microphone');
        }
        if (starting === attempt) starting = null;
        if (attempt.cancelled) {
            stream.getTracks().forEach(track => track.stop());
            return '';
        }
        const own = { stream, chunks: [], pending: '', heard: false, failed: !Recognition, stopping: false };
        own.recognitionEnded = new Promise(resolve => { own.recognitionDone = resolve; });
        try {
            if (record) {
                own.recorder = new MediaRecorder(stream);
                own.recorder.ondataavailable = event => { if (event.data.size) own.chunks.push(event.data); };
                own.recorder.start();
            }
        } catch (error) {
            stream.getTracks().forEach(track => track.stop());
            return Devices.explain(new DOMException('', 'NotSupportedError'), 'microphone');
        }
        session = own;
        own.hasRecognition = Boolean(Recognition);
        stream.getAudioTracks()[0].addEventListener('ended', () => {    // unplugged: stopping it ourselves sends no event
            if (session === own && !own.stopping && handlers.onLost) handlers.onLost();
        });
        if (Recognition) listen(own, handlers);
        return '';
    }

    // Stops the recorder and the microphone, and waits for the last audio and words.
    async function stop() {
        if (starting) { starting.cancelled = true; starting = null; }   // permission was not answered yet
        const own = session;
        if (!own) return;
        own.stopping = true;
        const recorderEnded = !own.recorder || own.recorder.state === 'inactive' ? Promise.resolve()
            : new Promise(resolve => { own.recorder.onstop = resolve; own.recorder.stop(); });
        if (own.recognition) { try { own.recognition.stop(); } catch (error) { /* already stopped */ } }
        const limit = ms => new Promise(resolve => setTimeout(resolve, ms));
        await Promise.all([
            Promise.race([recorderEnded, limit(3000)]),
            own.hasRecognition && !own.failed ? Promise.race([own.recognitionEnded, limit(2000)]) : null,
        ]);
        own.stream.getTracks().forEach(track => track.stop());
        session = null;
        if (own.cancelled) return;
        if ((own.failed || !own.heard) && own.chunks.length) {
            const type = own.recorder.mimeType || 'audio/webm';
            kept = { blob: new Blob(own.chunks, { type }), name: type.includes('mp4') ? 'answer.mp4' : 'answer.webm' };
        }
    }

    // Drops everything at once: used when leaving the page.
    function cancel() {
        if (starting) { starting.cancelled = true; starting = null; }
        kept = null;
        const own = session;
        if (!own) return;
        own.cancelled = own.stopping = true;
        if (own.recognition) { try { own.recognition.abort(); } catch (error) { /* already stopped */ } }
        if (own.recorder && own.recorder.state !== 'inactive') own.recorder.stop();
        own.stream.getTracks().forEach(track => track.stop());
        session = null;
    }

    return { start, stop, cancel, discard, isRecording, recording, hasLiveText: Boolean(Recognition),
             stream: () => (session ? session.stream : null) };
})();

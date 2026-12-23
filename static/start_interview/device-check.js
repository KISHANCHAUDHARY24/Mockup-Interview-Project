// The waiting room before the interview: optional checks of the speaker, microphone and camera.
// Nothing from these tests is sent to the server or kept.
const DeviceCheck = (() => {
    const $ = id => document.getElementById(id);
    const STATUS = { untested: '○ Not tested', testing: '… Testing', working: '✓ Working', problem: '! Problem', skipped: '– Skipped' };
    const WITHOUT = {
        speaker: 'every question is also shown as text',
        microphone: 'you can still type your answers',
        camera: 'it is optional',
    };
    const QUIET_AFTER_MS = 5000;    // silence before we say that nothing is heard
    const TEST_LIMIT_MS = 30000;    // the test microphone never stays on longer than this
    const TICK_MS = 60;
    const HEARD_LEVEL = 0.015;      // loudness (RMS, 0-1) above normal background noise
    const HEARD_TICKS = 5;          // about a third of a second of sound

    const status = { speaker: 'untested', microphone: 'untested', camera: 'untested' };
    let interviewer = null;
    let isOpen = false;
    let speakerRun = 0;             // these increase with each test, so an old one can't change a new one
    let micRun = 0;
    let micTimer = null;
    let audio = null;

    function setStatus(check, value, message) {
        status[check] = value;
        $(`check-${check}`).dataset.status = value;
        const label = $(`${check}-status`);
        if (label.textContent !== STATUS[value]) label.textContent = STATUS[value];
        if (message !== undefined) $(check === 'camera' ? 'camera-check-message' : `${check}-message`).textContent = message;
        $(`${check}-skip`).hidden = value !== 'untested';
        const missing = Object.keys(status).filter(name => status[name] !== 'working');
        $('join-note').textContent = missing.length
            ? missing.map(name => `${name[0].toUpperCase()}${name.slice(1)} ${{ problem: 'has a problem', skipped: 'skipped' }[status[name]] || 'not tested'}: ${WITHOUT[name]}.`).join(' ')
            : 'Everything works. You are ready.';
    }

    // --- Speaker ------------------------------------------------------------

    function speakerButton() {
        $('speaker-test').textContent = Voice.isMuted() ? 'Unmute and play test sound'
            : status.speaker === 'untested' ? 'Play test sound' : 'Play again';
        $('speaker-test').hidden = !Voice.supported();
    }

    function testSpeaker() {
        const run = ++speakerRun;
        stopMicrophone();           // or the microphone test would hear the interviewer
        if (Voice.isMuted()) {
            Voice.setMuted(false);
            document.dispatchEvent(new Event('voice-muted-changed'));
        }
        let started = false;
        $('speaker-answer').hidden = true;
        setStatus('speaker', 'testing', 'Playing…');
        Voice.speak(`Hello, I'm ${interviewer.name}. If you can hear me, your speaker is ready.`, interviewer.key, {
            onStart: () => {
                if (run !== speakerRun) return;
                started = true;
                Avatar.setState('speaking');
                $('speaker-message').textContent = 'Did you hear it?';
                $('speaker-answer').hidden = false;
            },
            onWord: Avatar.word,
            onDone: reason => {
                if (run !== speakerRun || !isOpen) return;
                Avatar.setState('idle');
                if (reason === 'stopped') {
                    if (status.speaker === 'testing') resetSpeaker();
                } else if (!started) {
                    setStatus('speaker', 'problem', "Your browser couldn't play the voice. Every question is also shown as text, so you can still take the interview.");
                }
                speakerButton();
            },
        });
    }

    function resetSpeaker() {
        $('speaker-answer').hidden = true;
        setStatus('speaker', 'untested', Voice.supported() ? '' : "This browser can't read questions aloud. They are always shown as text.");
        speakerButton();
    }

    function answerSpeaker(heard) {
        speakerRun += 1;
        Voice.stop();
        Avatar.setState('idle');
        $('speaker-answer').hidden = true;
        setStatus('speaker', heard ? 'working' : 'problem', heard ? ''
            : 'Turn up the volume, check that this tab is not muted, and check that your headphones or Bluetooth speaker are connected. Then play it again.');
        speakerButton();
        $('speaker-test').focus();
    }

    // --- Microphone -----------------------------------------------------------

    function stopMicrophone() {
        micRun += 1;
        clearInterval(micTimer);
        Dictation.cancel();
        if (audio) audio.close().catch(() => {});
        audio = null;
        $('mic-meter').hidden = true;
        $('mic-words').textContent = '';
        $('microphone-test').textContent = status.microphone === 'untested' ? 'Test microphone' : 'Test again';
        if (status.microphone === 'testing') {
            setStatus('microphone', 'untested', '');
            $('microphone-test').textContent = 'Test microphone';
        }
    }

    function liveTextNote(failed) {
        return !Dictation.hasLiveText || failed
            ? " Live text isn't available, so your recording will be turned into text after you submit." : '';
    }

    async function testMicrophone() {
        speakerRun += 1;
        Voice.stop();               // the interviewer must not be heard by the microphone
        if (status.speaker === 'testing') resetSpeaker();
        Avatar.setState('idle');
        stopMicrophone();
        const run = micRun;
        let noText = false;
        let words = '';
        const heard = () => {
            if (run === micRun && status.microphone !== 'working') {
                setStatus('microphone', 'working', `We can hear you.${liveTextNote(noText)}`);
            }
        };
        const showWords = text => {
            if (run !== micRun) return;
            $('mic-words').textContent = `${words} ${text}`.trim().slice(-160);
            if ($('mic-words').textContent) heard();
        };
        setStatus('microphone', 'testing', 'Waiting for permission…');
        $('microphone-test').textContent = 'Stop test';
        const problem = await Dictation.start({
            onText: text => { words = `${words} ${text}`; showWords(''); },
            onInterim: showWords,
            onNoText: () => {
                noText = true;
                if (run === micRun && status.microphone === 'working') setStatus('microphone', 'working', `We can hear you.${liveTextNote(true)}`);
            },
            onLost: () => {
                if (run !== micRun) return;
                setStatus('microphone', 'problem', 'The microphone was disconnected. Connect it, then test again.');
                stopMicrophone();
            },
        }, { record: false });
        if (run !== micRun) return;
        if (problem) {
            setStatus('microphone', 'problem', `${problem} You can also type your answers.`);
            stopMicrophone();
            return;
        }
        setStatus('microphone', 'testing', 'Listening. Say a few words.');
        listDevices('microphone');
        watchLevel(run, heard);
    }

    // Moves the bar with the loudness of the microphone, which also shows that it really picks up sound.
    function watchLevel(run, heard) {
        const Context = window.AudioContext || window.webkitAudioContext;
        let analyser = null;
        if (Context) {
            audio = new Context();
            audio.resume().catch(() => {});
            analyser = audio.createAnalyser();
            analyser.fftSize = 1024;
            audio.createMediaStreamSource(Dictation.stream()).connect(analyser);
            $('mic-meter').hidden = false;
        }
        const samples = new Float32Array(1024);
        const begin = Date.now();
        let loudTicks = 0;
        micTimer = setInterval(() => {
            if (run !== micRun) return;
            if (analyser) {
                analyser.getFloatTimeDomainData(samples);
                const loudness = Math.sqrt(samples.reduce((sum, value) => sum + value * value, 0) / samples.length);
                const decibels = 20 * Math.log10(loudness || 1e-6);     // people hear loudness on this scale
                $('mic-level').style.width = `${Math.round(Math.max(0, Math.min(1, (decibels + 60) / 50)) * 100)}%`;
                loudTicks = loudness > HEARD_LEVEL ? loudTicks + 1 : Math.max(0, loudTicks - 1);
                if (loudTicks >= HEARD_TICKS) heard();
            }
            const time = Date.now() - begin;
            if (time > QUIET_AFTER_MS && status.microphone === 'testing') {
                setStatus('microphone', 'problem', "We can't hear anything yet. Check that the microphone is not muted, and speak closer to it.");
            }
            if (time > TEST_LIMIT_MS) {
                if (status.microphone === 'problem') $('microphone-message').textContent = "We couldn't hear anything. Check that the microphone is not muted, then test again. You can also type your answers.";
                stopMicrophone();
            }
        }, TICK_MS);
    }

    // --- Lists of devices --------------------------------------------------------

    async function listDevices(kind) {
        const devices = await Devices.list(kind).catch(() => []);
        const select = $(`${kind}-select`);
        const standard = document.createElement('option');
        standard.value = '';
        standard.textContent = 'Browser default';
        select.replaceChildren(standard, ...devices.map(device => {
            const option = document.createElement('option');
            option.value = device.id;
            option.textContent = device.name;
            option.dataset.isDefault = device.isDefault;
            return option;
        }));
        select.value = devices.some(device => device.id === Devices.chosen(kind)) ? Devices.chosen(kind) : '';
        $(`${kind}-choice`).hidden = devices.length < 2;
        if (kind === 'microphone') defaultNote();
    }

    function defaultNote() {
        const option = $('microphone-select').selectedOptions[0];
        $('microphone-default-note').hidden = !option || !option.value || option.dataset.isDefault === 'true' || !Dictation.hasLiveText;
    }

    function chooseMicrophone() {
        Devices.choose('microphone', $('microphone-select').value);
        defaultNote();
        testMicrophone();
    }

    // --- Camera ---------------------------------------------------------------------

    function cameraChanged(state, message) {
        if (!isOpen) return;
        const worked = state === 'off' && status.camera === 'working';      // turned off after it was seen working
        setStatus('camera', worked ? 'working' : { on: 'working', waiting: 'testing', problem: 'problem', off: 'untested' }[state],
            worked ? 'The camera is off now.' : state === 'waiting' ? 'Waiting for permission…' : message);
        $('camera-test').disabled = state === 'waiting';
        $('camera-test').textContent = { on: 'Turn camera off', problem: 'Try again' }[state] || 'Turn camera on';
        if (state === 'on') listDevices('camera');
    }

    // --- Opening and closing -----------------------------------------------------------

    function open(details) {
        interviewer = details.interviewer;
        isOpen = true;
        document.querySelector('.room').classList.add('checking');
        $('check-summary').textContent = details.summary;
        $('join-button').textContent = details.joinLabel;
        $('device-check').hidden = false;
        resetSpeaker();
        setStatus('microphone', 'untested', '');
        $('microphone-test').textContent = 'Test microphone';
        cameraChanged(Camera.isOn() ? 'on' : 'off', '');
        listDevices('microphone');
        listDevices('camera');
        $('check-title').focus();
    }

    // Ends every test and turns the test microphone off. A camera that is on stays on.
    function close() {
        if (!isOpen) return;
        isOpen = false;
        speakerRun += 1;
        Voice.stop();
        stopMicrophone();
        document.querySelector('.room').classList.remove('checking');
        $('device-check').hidden = true;
    }

    function init(onJoin) {
        $('speaker-test').addEventListener('click', testSpeaker);
        $('speaker-yes').addEventListener('click', () => answerSpeaker(true));
        $('speaker-no').addEventListener('click', () => answerSpeaker(false));
        $('microphone-test').addEventListener('click', () => (Dictation.isRecording() || status.microphone === 'testing' ? stopMicrophone() : testMicrophone()));
        $('microphone-select').addEventListener('change', chooseMicrophone);
        $('camera-test').addEventListener('click', Camera.toggle);
        $('camera-select').addEventListener('change', event => { Devices.choose('camera', event.target.value); Camera.on(); });
        Object.keys(status).forEach(check => $(`${check}-skip`).addEventListener('click', () => {
            setStatus(check, 'skipped', '');
            $(`${check}-test`).focus();
        }));
        document.addEventListener('voice-muted-changed', () => { if (isOpen) speakerButton(); });
        if (navigator.mediaDevices && navigator.mediaDevices.addEventListener) {
            navigator.mediaDevices.addEventListener('devicechange', () => {
                if (isOpen) { listDevices('microphone'); listDevices('camera'); }
            });
        }
        Camera.onChange(cameraChanged);
        $('join-button').addEventListener('click', () => { close(); onJoin(); });
    }

    return { init, open, close };
})();

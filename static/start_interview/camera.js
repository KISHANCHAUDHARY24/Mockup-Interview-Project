// Webcam preview. The stream only ever goes to the <video> on this page: it is never recorded,
// uploaded or analysed.
const Camera = (() => {
    let stream = null;
    let request = 0;            // increases on every on/off, so a late permission answer can be ignored
    let listener = () => {};    // told about every change: ('off' | 'waiting' | 'on' | 'problem', message)

    function show(state, message = '') {
        const video = document.getElementById('camera-video');
        const placeholder = document.getElementById('camera-placeholder');
        video.srcObject = stream;
        video.hidden = !stream;
        placeholder.hidden = Boolean(stream);
        placeholder.textContent = { waiting: 'Waiting…', problem: 'Camera not available' }[state] || 'Camera off';
        document.getElementById('camera-message').textContent = message;
        document.getElementById('camera-toggle').disabled = state === 'waiting';
        setIconButton('camera-toggle', stream ? 'camera' : 'camera-off', stream ? 'Turn camera off' : 'Turn camera on');
        listener(state, message);
    }

    function release() {
        request += 1;
        if (stream) stream.getTracks().forEach(track => track.stop());
        stream = null;
    }

    function off() {
        release();
        show('off');
    }

    async function on() {
        release();
        const mine = request;
        show('waiting');
        try {
            const opened = await Devices.open('camera');
            if (mine !== request) {
                opened.getTracks().forEach(track => track.stop());
                return;
            }
            stream = opened;
            stream.getVideoTracks()[0].addEventListener('ended', () => {
                if (stream !== opened) return;
                release();
                show('problem', 'The camera was disconnected. Connect it, then turn it on again.');
            });
            show('on');
        } catch (error) {
            if (mine === request) show('problem', Devices.explain(error, 'camera'));
        }
    }

    const isOn = () => Boolean(stream);
    const toggle = () => (stream ? off() : on());

    function init() {
        document.getElementById('camera-toggle').addEventListener('click', toggle);
    }

    return { init, on, off, toggle, isOn, onChange: callback => { listener = callback; } };
})();

// Microphones and cameras: opening them, remembering the chosen one, and explaining problems.
// The setup check and the interview both use this, so they behave and speak the same way.
const Devices = (() => {
    const KINDS = { microphone: 'audioinput', camera: 'videoinput' };
    const storageKey = kind => `interview-${kind}`;
    const chosen = { microphone: '', camera: '' };      // '' is the browser's default device
    Object.keys(KINDS).forEach(kind => {
        try { chosen[kind] = sessionStorage.getItem(storageKey(kind)) || ''; } catch (error) { /* storage is blocked */ }
    });

    function choose(kind, id) {
        chosen[kind] = id;
        try {
            if (id) sessionStorage.setItem(storageKey(kind), id);
            else sessionStorage.removeItem(storageKey(kind));
        } catch (error) { /* storage is blocked */ }
    }

    function constraints(kind) {
        const id = chosen[kind];
        const device = id ? { deviceId: { exact: id } } : {};
        if (kind === 'microphone') return { audio: id ? device : true };
        return { audio: false, video: { width: { ideal: 640 }, height: { ideal: 480 }, ...(id ? device : { facingMode: 'user' }) } };
    }

    // Asks for permission if needed. A chosen device that is gone is replaced by the default one.
    async function open(kind) {
        if (!window.isSecureContext) throw new DOMException('', 'SecurityError');
        if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) throw new DOMException('', 'NotSupportedError');
        try {
            return await navigator.mediaDevices.getUserMedia(constraints(kind));
        } catch (error) {
            if (!chosen[kind] || !['OverconstrainedError', 'NotFoundError'].includes(error.name)) throw error;
            choose(kind, '');
            return navigator.mediaDevices.getUserMedia(constraints(kind));
        }
    }

    function explain(error, kind) {
        switch (error.name) {
            case 'NotAllowedError':
                return /system/i.test(error.message)
                    ? `Your computer's privacy settings are blocking the ${kind}. Allow it for this browser there, then try again.`
                    : `Your browser is blocking the ${kind}. Click the icon beside the web address, allow the ${kind}, then try again.`;
            case 'NotFoundError':
            case 'OverconstrainedError':
                return `No ${kind} was found. Connect one, then try again.`;
            case 'NotReadableError':
            case 'AbortError':
                return `The ${kind} could not be started. Another app such as Zoom or Teams may be using it. Close that app, then try again.`;
            case 'SecurityError':
                return `The ${kind} only works on a secure page. Open this site with https:// at the start of the address.`;
            case 'NotSupportedError':
                return `This browser can't use the ${kind} here. Try Chrome or Edge.`;
            default:
                return `The ${kind} could not be started. Try again, or reload the page.`;
        }
    }

    // Devices to choose from. Browsers hide names and IDs until permission is given, so this may be empty.
    // `isDefault` marks the device the browser uses when nothing is chosen, when the browser says so.
    async function list(kind) {
        if (!navigator.mediaDevices || !navigator.mediaDevices.enumerateDevices) return [];
        const all = (await navigator.mediaDevices.enumerateDevices()).filter(device => device.kind === KINDS[kind] && device.deviceId);
        const standard = all.find(device => device.deviceId === 'default');
        return all.filter(device => !['default', 'communications'].includes(device.deviceId)).map((device, index) => ({
            id: device.deviceId,
            name: device.label || `${kind === 'camera' ? 'Camera' : 'Microphone'} ${index + 1}`,
            isDefault: Boolean(standard && standard.groupId === device.groupId),
        }));
    }

    return { open, explain, list, choose, chosen: kind => chosen[kind] };
})();

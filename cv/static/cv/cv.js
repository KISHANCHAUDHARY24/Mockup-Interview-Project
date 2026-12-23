// Interview from a CV: read it, let the candidate check the result, and send that with the form.
// The file and the pasted text have no name attribute, so the form itself never sends them.
(() => {
    const get = id => document.getElementById(id);
    const box = get('cvBox'), form = get('interviewForm');
    const file = get('cvFile'), text = get('cvText'), readButton = get('cvRead');
    const status = get('cvStatus'), input = get('cvInput'), result = get('cvResult');
    const fields = { skills: get('cvSkills'), projects: get('cvProjects'), experience: get('cvExperience'), education: get('cvEducation') };
    const MAX_SIZE = 5 * 1024 * 1024;
    let reading = false;

    const progress = text => { status.textContent = text; };
    const fail = message => showPopup(message, true);
    const hasResult = () => Object.values(fields).some(field => field.value.trim());
    const waiting = () => !hasResult() && (file.files.length > 0 || text.value.trim() !== '');
    const show = () => {
        result.hidden = !hasResult();
        input.hidden = hasResult();
    };

    async function readCv() {
        if (reading) return;
        const chosen = file.files[0];
        if (!chosen && !text.value.trim()) return fail('Please choose a PDF file or paste the text of your CV.');
        if (chosen && chosen.size > MAX_SIZE) return fail('Your CV must be smaller than 5 MB.');
        const data = new FormData();
        data.append('csrfmiddlewaretoken', form.querySelector('[name=csrfmiddlewaretoken]').value);
        if (chosen) data.append('cv', chosen); else data.append('text', text.value);
        reading = true;
        readButton.disabled = true;
        progress('Reading your CV. This can take up to a minute…');
        try {
            const response = await fetch(box.dataset.url, { method: 'POST', body: data });
            const reply = await response.json().catch(() => ({}));
            if (!response.ok) return fail(reply.error || 'Something went wrong. Please try again.');
            fields.skills.value = reply.cv.skills.join(', ');
            ['projects', 'experience', 'education'].forEach(key => { fields[key].value = reply.cv[key].join('\n'); });
            file.value = '';
            text.value = '';
            show();
            get('cvResultTitle').focus();
        } catch (error) {
            fail('No connection to the server. Please try again.');
        } finally {
            progress('');
            reading = false;
            readButton.disabled = false;
        }
    }

    readButton.addEventListener('click', readCv);
    get('cvRemove').addEventListener('click', () => {
        Object.values(fields).forEach(field => { field.value = ''; });
        showPopup('Your CV was removed.');
        show();
        file.focus();
    });
    form.addEventListener('submit', event => {
        if (!waiting() && !reading) return;
        event.preventDefault();     // a chosen CV that was not read yet would be silently ignored
        box.scrollIntoView({ block: 'start' });
        if (!reading) fail('Press "Read my CV" first, or take it out to go on without it.');
    });
    window.addEventListener('pageshow', show);      // also after the Back button restores the form
    show();
})();

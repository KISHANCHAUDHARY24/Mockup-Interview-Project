document.addEventListener('DOMContentLoaded', function () {
    const form = document.getElementById('interviewForm');

    // Prevent default form submission and let Django handle it
    form.addEventListener('submit', function (e) {
        const jobRole = document.getElementById('jobRole').value.trim();
        const roleTrack = document.getElementById('roleTrack').value;
        const industry = document.getElementById('industry').value;
        const experienceLevel = document.getElementById('experienceLevel').value;
        const interviewType = document.getElementById('interviewType').value;

        if (!jobRole || !roleTrack || !industry || !experienceLevel || !interviewType) {
            e.preventDefault();
            showPopup('Please fill in all required fields.', true);
            return;
        }
        // Let the form submit normally to the backend
    });

    // Questions and time on each length choice, for the chosen interview type.
    // System design is only for some levels; below them the interview is a technical one.
    const { lengths, system_design_levels: designLevels, coding_tracks: codingTracks } = JSON.parse(document.getElementById('length-data').textContent);
    const type = document.getElementById('interviewType');
    const level = document.getElementById('experienceLevel');
    const track = document.getElementById('roleTrack');
    const range = values => {
        const low = Math.min(...values), high = Math.max(...values);
        return low === high ? `${low}` : `${low}–${high}`;
    };
    function showLengths() {
        const isTechnical = type.value === 'system_design' && level.value && !designLevels.includes(level.value);
        const chosen = isTechnical ? 'technical' : type.value;
        document.querySelectorAll('.length-detail').forEach(detail => {
            const { types, follow_ups: followUps } = lengths[detail.dataset.length];
            // Before a role track is chosen, show the range with and without a coding exercise.
            const kinds = track.value ? [codingTracks.includes(track.value) ? 'coding' : 'plain'] : ['plain', 'coding'];
            const options = (chosen ? [types[chosen]] : Object.values(types)).flatMap(item => kinds.map(kind => item[kind]));
            const coding = options.every(o => o.coding) ? ' Includes a coding exercise.' : '';
            detail.textContent = `${range(options.map(o => o.questions))} questions and up to ${followUps} follow-ups. `
                + `Up to ${range(options.map(o => o.minutes))} min, plus follow-ups.${coding}`;
        });
    }
    type.addEventListener('change', showLengths);
    level.addEventListener('change', showLengths);
    track.addEventListener('change', showLengths);
    window.addEventListener('pageshow', showLengths);   // also after the Back button restores the form
    showLengths();

    document.querySelectorAll('input:not([type=radio]), select, textarea').forEach(input => {
        input.addEventListener('focus', () => {
            input.parentElement.classList.add('focused');
        });
        input.addEventListener('blur', () => {
            input.parentElement.classList.remove('focused');
        });
    });
});
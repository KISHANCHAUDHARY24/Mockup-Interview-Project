// Runs the interview: loads questions, keeps the time, gets hints and sends answers.
// Question, hint and answer text is always written with textContent, never as HTML.
(() => {
    const $ = id => document.getElementById(id);
    const urls = document.body.dataset;
    const csrfToken = document.querySelector('[name=csrfmiddlewaretoken]').value;
    const RETRY_SECONDS = 30;       // least time left to try again after a failed submit
    const EMPTY_ANSWER = 'Please speak or type your answer first.';

    let question = null;            // the server's data for the question on screen
    let started = false;            // the candidate has begun: the voice may speak
    let joined = false;             // the setup check was passed, or this is a return to a running interview
    let busy = false;               // an answer is being sent
    let leaving = false;            // leaving on purpose, so no warning is needed
    let timedOut = false;           // time ran out on this question
    let timer = null;
    let deadline = 0;
    let speechLimit = null;
    let hintRequest = null;

    // --- Messages ---------------------------------------------------------

    function announce(text) {
        $('announcer').textContent = text;
    }

    let closeError = () => {};

    function showError(message) {
        closeError();
        closeError = showPopup(message, true);
    }

    function clearError() {
        closeError();
        $('error').hidden = true;
    }

    // --- Requests ---------------------------------------------------------

    async function request(url, body) {
        const headers = { 'X-Requested-With': 'XMLHttpRequest' };
        if (body) headers['X-CSRFToken'] = csrfToken;
        let response, data;
        try {
            response = await fetch(url, { method: body ? 'POST' : 'GET', body, headers });
            data = await response.json();
        } catch (error) {
            throw new Error('Could not reach the server. Check your connection and try again.');
        }
        if (!response.ok || data.error) throw new Error(data.error || 'Something went wrong. Please try again.');
        return data;
    }

    function go(url) {
        leaving = true;
        cleanUp();
        window.location.href = url;
    }

    function cleanUp() {
        clearInterval(timer);
        clearTimeout(speechLimit);
        DeviceCheck.close();
        CodeRunner.stop();
        Voice.stop();
        Dictation.cancel();
        Camera.off();
    }

    // --- Timer ------------------------------------------------------------

    function showTime(seconds) {
        $('time-left').textContent = `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, '0')}`;
        $('timer').classList.toggle('low', seconds <= 30 && seconds > 10);
        $('timer').classList.toggle('critical', seconds <= 10);
        $('timer-label').textContent = seconds <= 10 ? 'Hurry' : seconds <= 30 ? 'Almost out of time' : 'Time left';
    }

    const secondsLeft = () => Math.max(0, Math.ceil((deadline - Date.now()) / 1000));

    // Counts to a clock time, so a slow background tab still shows and ends at the right moment.
    function startTimer(seconds) {
        clearInterval(timer);
        deadline = Date.now() + seconds * 1000;
        if (question.coding) Coding.setDeadline(deadline);
        let last = seconds;
        showTime(seconds);
        timer = setInterval(() => {
            const left = secondsLeft();
            if (left === last) return;
            if (question.coding && last > 300 && left <= 300) announce('5 minutes left');
            [30, 10].forEach(mark => { if (last > mark && left <= mark && left > 0) announce(`${left} seconds left`); });
            last = left;
            showTime(left);
            if (left === 0) {
                clearInterval(timer);
                timedOut = true;
                submit();
            }
        }, 250);
    }

    // --- The interviewer's voice -------------------------------------------

    function voiceButtons(speaking) {
        $('replay-voice').disabled = !started || busy || !question || Dictation.isRecording() || Voice.isMuted() || !Voice.supported();
        $('pause-voice').disabled = !speaking;
        setIconButton('pause-voice', 'pause', 'Pause voice');
        setIconButton('mute-voice', Voice.isMuted() ? 'sound-off' : 'sound', Voice.isMuted() ? 'Unmute interviewer' : 'Mute interviewer');
        $('mute-voice').disabled = !Voice.supported();
    }

    function say(onDone) {
        Voice.speak(question.question, question.interviewer.key, {
            onStart: () => { Avatar.setState('speaking'); voiceButtons(true); },
            onWord: Avatar.word,
            onDone: reason => {
                if (!busy) Avatar.setState(reason === 'blocked' ? 'idle' : 'listening');
                voiceButtons(false);
                onDone(reason);
            },
        });
    }

    // Reads the question, then starts the timer.
    function ask() {
        const asked = question;
        let begun = false;
        const begin = () => {
            clearTimeout(speechLimit);
            if (begun || asked !== question || busy || leaving) return;
            begun = true;
            startTimer(asked.time_limit);
        };
        clearInterval(timer);
        showTime(asked.time_limit);
        // Some browsers never report the end of speech, so the timer starts after a generous limit anyway.
        const words = asked.question.split(/\s+/).length;
        speechLimit = setTimeout(begin, (6 + words * 0.7) * 1000);
        say(reason => {
            if (reason !== 'blocked') { begin(); return; }
            clearTimeout(speechLimit);
            if (asked === question && !leaving) waitForStart();
        });
    }

    // --- Showing a question -------------------------------------------------

    function showProgress() {
        const list = $('round-steps');
        list.replaceChildren(...question.round_names.map((name, index) => {
            const step = document.createElement('li');
            const position = index + 1 - question.round_number;
            step.className = `round-step ${position < 0 ? 'done' : position === 0 ? 'current' : 'upcoming'}`;
            step.textContent = position < 0 ? `✓ ${name}` : name;
            const state = document.createElement('span');
            state.className = 'sr-only';
            state.textContent = position < 0 ? ' (done)' : position === 0 ? ' (current)' : ' (upcoming)';
            step.appendChild(state);
            if (position === 0) step.setAttribute('aria-current', 'step');
            return step;
        }));
        $('question-count').textContent = `Question ${question.current} of ${question.total}`;
        $('round-info').textContent = question.round_name;
    }

    function showHint(text) {
        $('hint-text').textContent = text ? `Hint: ${text}` : '';
        const button = $('hint-button');
        button.hidden = !question.hint_allowed;
        button.disabled = Boolean(text);
        button.textContent = text ? `Hint used (−${question.hint_penalty})` : `Get a hint (−${question.hint_penalty} points)`;
    }

    // The question with its tool: the text box, or the code editor for a coding question.
    function showWorkspace(visible) {
        const coding = Boolean(question.coding);
        $('question-panel').hidden = !visible;
        $('answer-panel').hidden = !visible || coding;
        $('code-panel').hidden = !visible || !coding;
        document.querySelector('.room').classList.toggle('coding', visible && coding);
        $(coding ? 'code-actions' : 'answer-actions').append($('hint-button'), $('submit-button'));
    }

    // Before the first question: the setup check. Its Join click also lets the browser speak.
    function openCheck() {
        const type = question.interview_type ? `${question.interview_type} interview` : 'Interview';
        $('start-panel').hidden = true;
        showWorkspace(false);
        showTime(question.time_limit);
        DeviceCheck.open({
            interviewer: question.interviewer,
            summary: question.max_minutes
                ? `${type} (${question.length}) with ${question.interviewer.name} · ${question.total} questions · up to about ${question.max_minutes} minutes, plus follow-ups${question.has_coding ? ' · includes a coding exercise' : ''}`
                : `Question ${question.current} of ${question.total} with ${question.interviewer.name}`,
            joinLabel: joined ? 'Continue interview' : 'Join interview',
        });
    }

    function waitForStart() {
        started = false;
        joined = true;
        Avatar.setState('idle');
        $('start-name').textContent = question.interviewer.name;
        showWorkspace(false);
        $('start-panel').hidden = false;
        showTime(question.time_limit);
        voiceButtons(false);
        $('start-button').focus();
    }

    function begin() {
        started = joined = true;
        guardBackButton();
        $('start-panel').hidden = true;
        showWorkspace(true);
        if (question.coding) Coding.start();
        const followUp = question.question_type === 'follow_up';
        announce(`${followUp ? 'Follow-up to question' : 'Question'} ${question.current} of ${question.total}, `
            + `${question.round_name}. ${question.question}`);
        // On touch screens focusing the text box would open the keyboard over the question.
        if (window.matchMedia('(pointer: fine)').matches) {
            if (question.coding) Coding.focus();
            else $('text-answer').focus({ preventScroll: true });
        }
        ask();
    }

    function show(data) {
        const isFirstLoad = !question;
        question = data;
        timedOut = false;
        clearError();
        if (isFirstLoad) {
            Avatar.draw(data.interviewer);
            Avatar.setState('idle');
        }
        showProgress();
        const followUp = data.question_type === 'follow_up';
        $('plan-note').textContent = data.note || '';
        $('follow-up-label').textContent = followUp ? `Follow-up ${data.follow_up_number}` : '';
        $('question-text').textContent = data.question;
        $('parent-question').textContent = followUp ? `Original question: ${data.parent_question}` : '';
        $('submitted').hidden = !data.submitted_code;
        $('submitted-code').textContent = data.submitted_code || '';
        $('problem').hidden = !data.coding;
        if (data.coding) {
            Coding.open(data.coding);
            data.time_limit = Coding.secondsLeft(data.time_limit);      // a refresh gives no extra time
        } else {
            Coding.close();
        }
        $('text-answer').value = '';
        $('live-transcript').textContent = '';
        $('mic-status').textContent = '';
        Dictation.discard();
        showRecording();
        showHint(data.hint);
        if (started) begin();
        else if (data.current === 1 && data.question_type === 'main') openCheck();
        else waitForStart();
    }

    async function load() {
        clearError();
        $('question-panel').hidden = false;
        try {
            const data = await request(urls.interviewUrl);
            if (data.redirect) go(data.redirect);
            else show(data);
        } catch (error) {
            $('question-panel').hidden = true;
            // Without a question there is nothing to do but try again, so this message stays.
            $('error-text').textContent = error.message;
            $('error').hidden = false;
        }
    }

    // --- Speaking an answer --------------------------------------------------

    function micButton() {
        const on = Dictation.isRecording();
        setIconButton('mic-button', on ? 'stop' : 'mic', on ? 'Stop speaking' : 'Start speaking');
        $('mic-button').classList.toggle('recording-now', on);
    }

    function showRecording() {
        const kept = Dictation.recording();
        const player = $('recording-audio');
        if (player.src) URL.revokeObjectURL(player.src);
        if (kept) player.src = URL.createObjectURL(kept.blob);
        else player.removeAttribute('src');
        $('recording').hidden = !kept;
    }

    function addSpokenText(text) {
        const box = $('text-answer');
        const atEnd = box.selectionStart === box.value.length;
        const [from, to] = [box.selectionStart, box.selectionEnd];
        box.value += (box.value && !/\s$/.test(box.value) ? ' ' : '') + text;
        if (!atEnd) box.setSelectionRange(from, to);     // the candidate is editing: leave the cursor there
        box.scrollTop = box.scrollHeight;
    }

    async function toggleMic() {
        const button = $('mic-button');
        if (busy || button.disabled) return;
        button.disabled = true;
        if (Dictation.isRecording()) {
            await Dictation.stop();
            $('mic-status').textContent = Dictation.recording()
                ? 'No live text for this recording. It will be turned into text after you submit. Recording again replaces it.'
                : 'Microphone off. You can edit the text before you submit.';
        } else {
            Voice.stop();       // the microphone must not pick up the interviewer
            $('mic-status').textContent = 'Waiting for the microphone…';
            const problem = await Dictation.start({
                onText: addSpokenText,
                onInterim: text => { $('live-transcript').textContent = text; },
                onLost: () => setTimeout(async () => {      // gives the recorder time to hand over the last audio
                    if (busy || !Dictation.isRecording()) return;
                    await toggleMic();
                    $('mic-status').textContent = 'The microphone was disconnected. What you said so far is kept.';
                }, 200),
            });
            $('mic-status').textContent = (problem && `${problem} You can also type your answer.`) || (Dictation.isRecording() ? 'Listening. Speak your answer.' : '');
        }
        showRecording();
        micButton();
        voiceButtons(false);
        button.disabled = busy;
    }

    // --- Hints ----------------------------------------------------------------

    async function getHint() {
        if (busy || hintRequest || question.hint) return;
        const asked = question;
        clearError();
        $('hint-button').disabled = true;
        $('hint-button').textContent = 'Getting a hint…';
        $('submit-button').disabled = true;     // the hint has to be saved before the answer is sent
        hintRequest = request(urls.hintUrl, new FormData());
        try {
            asked.hint = (await hintRequest).hint;
        } catch (error) {
            showError(error.message);
        }
        hintRequest = null;
        if (asked !== question) return;
        showHint(asked.hint);
        $('submit-button').disabled = busy;
    }

    // --- Sending an answer -----------------------------------------------------

    function setBusy(value) {
        busy = value;
        ['submit-button', 'mic-button', 'end-interview', 'discard-recording'].forEach(id => { $(id).disabled = value; });
        $('hint-button').disabled = value || Boolean(question.hint);
        $('text-answer').readOnly = value;
        if (question.coding) Coding.setBusy(value);
        $('submit-button').textContent = value ? 'Sending…' : 'Submit answer';
    }

    async function submit() {
        if (busy || !started || leaving) return;
        const missing = question.coding ? Coding.blocker() : hasUnsentAnswer() ? '' : EMPTY_ANSWER;
        if (!timedOut && missing) {
            showError(missing);
            return;
        }
        if ($('end-dialog').open) $('end-dialog').close();
        const remaining = secondsLeft();
        const timerWasRunning = deadline > 0;
        setBusy(true);
        clearInterval(timer);
        clearTimeout(speechLimit);
        clearError();
        Voice.stop();
        if (hintRequest) await hintRequest.catch(() => {});
        await Dictation.stop();
        micButton();
        showRecording();
        $('mic-status').textContent = '';

        const text = $('text-answer').value.trim();
        const audio = Dictation.recording();
        const resume = message => {
            setBusy(false);
            Avatar.setState('listening');
            voiceButtons(false);
            showError(message);
            if (!timedOut) startTimer(timerWasRunning && remaining ? Math.max(remaining, RETRY_SECONDS) : question.time_limit);
        };
        if (!text && !audio && !timedOut && !question.coding) {
            setBusy(false);
            Avatar.setState('listening');
            voiceButtons(false);
            showError(EMPTY_ANSWER);
            startTimer(timerWasRunning && remaining ? remaining : question.time_limit);
            return;
        }

        const form = new FormData();
        if (question.coding) {
            const answer = await Coding.finish();
            form.append('code', answer.code);
            form.append('language', answer.language);
            form.append('testResults', answer.results);
        } else {
            form.append('textAnswer', text);
        }
        if (audio) form.append('audioAnswer', audio.blob, audio.name);
        form.append('isTimerTriggered', timedOut);
        // Lets the server notice an answer that is sent again because its reply got lost.
        form.append('questionNumber', question.current);
        form.append('followUpNumber', question.follow_up_number);
        Avatar.setState('thinking');
        voiceButtons(false);
        try {
            const data = await request(urls.interviewUrl, form);
            if (question.coding) Coding.clearDraft();
            if (data.redirect) { go(data.redirect); return; }
            deadline = 0;
            setBusy(false);
            show(data);
        } catch (error) {
            resume(timedOut ? `${error.message} Your time is up, but your answer is still here: press Submit to send it.`
                : `${error.message} Your answer is still here.`);
        }
    }

    // --- Ending ------------------------------------------------------------------

    const hasUnsentAnswer = () => Boolean(started && (question.coding ? Coding.isChanged() : $('text-answer').value.trim() || Dictation.isRecording() || Dictation.recording()));

    // The interview has begun and is not finished, so leaving the page needs a clear yes.
    const inProgress = () => Boolean(question && joined && !leaving);
    let exitUrl = '';               // where "End" leads when there is no answer to report on

    // Asks before leaving. `url` is the page the candidate wanted to open.
    function confirmLeaving(url) {
        exitUrl = url;
        if (busy) showError('Your answer is being sent. Please wait a moment.');
        else if (!$('end-dialog').open) confirmEnd();
    }

    // The Back button cannot be blocked, so one extra history entry catches the first press.
    function guardBackButton() {
        if (!history.state?.interview) history.pushState({ interview: true }, '');
    }

    const hasReport = () => question.current > 1 || question.question_type === 'follow_up';

    function confirmEnd() {
        if (busy) return;
        // While a follow-up is open, its main question already has an answer.
        const left = question ? question.total - question.current + (question.question_type === 'main' ? 1 : 0) : 0;
        $('end-text').textContent = (left ? `${left} ${left === 1 ? 'question is' : 'questions are'} still unanswered. ` : '')
            + (hasUnsentAnswer() ? 'The answer you are working on has not been submitted and will be lost. ' : '')
            + (hasReport() ? 'Your report will only cover the answers you submitted.' : 'You have not submitted an answer, so there will be no report.');
        $('end-confirm').textContent = hasReport() ? 'End and see report' : 'End interview';
        $('end-dialog').showModal();
    }

    // --- Start -------------------------------------------------------------------

    $('start-button').addEventListener('click', begin);
    $('open-check').addEventListener('click', openCheck);
    $('retry-load').addEventListener('click', load);
    $('replay-voice').addEventListener('click', () => say(() => {}));
    $('pause-voice').addEventListener('click', () => {
        const paused = Voice.togglePause();
        setIconButton('pause-voice', paused ? 'play' : 'pause', paused ? 'Resume voice' : 'Pause voice');
        Avatar.setState(paused ? 'idle' : 'speaking');
    });
    $('mute-voice').addEventListener('click', () => {
        Voice.setMuted(!Voice.isMuted());
        document.dispatchEvent(new Event('voice-muted-changed'));
    });
    document.addEventListener('voice-muted-changed', () => voiceButtons(false));
    $('mic-button').addEventListener('click', toggleMic);
    $('discard-recording').addEventListener('click', () => { Dictation.discard(); showRecording(); $('mic-status').textContent = ''; });
    $('hint-button').addEventListener('click', getHint);
    $('answer-panel').addEventListener('submit', event => { event.preventDefault(); submit(); });
    $('text-answer').addEventListener('keydown', event => {
        if (event.key === 'Enter' && (event.ctrlKey || event.metaKey)) { event.preventDefault(); submit(); }
    });
    $('end-interview').addEventListener('click', () => confirmLeaving(urls.homeUrl));
    $('end-cancel').addEventListener('click', () => $('end-dialog').close());
    $('end-confirm').addEventListener('click', () => go(hasReport() ? urls.feedbackUrl : exitUrl));
    document.addEventListener('click', event => {
        const link = event.target.closest('a[href]');
        const opensElsewhere = event.ctrlKey || event.metaKey || event.shiftKey || (link && link.target);
        if (!link || opensElsewhere || !inProgress()) return;
        event.preventDefault();
        confirmLeaving(link.href);
    });
    window.addEventListener('popstate', event => {
        if (event.state?.interview) return;
        if (inProgress()) {
            history.forward();
            confirmLeaving(urls.homeUrl);
        } else {
            history.back();
        }
    });
    window.addEventListener('beforeunload', event => {
        // Refresh, closing the tab or a typed address: only the browser's own question is possible.
        if (inProgress()) { event.preventDefault(); event.returnValue = ''; }
    });
    window.addEventListener('pagehide', cleanUp);
    // Coming back with the browser's Back button: ask the server where the interview is now.
    window.addEventListener('pageshow', event => { if (event.persisted) window.location.reload(); });

    Camera.init();
    DeviceCheck.init(begin);
    voiceButtons(false);
    load();
})();
